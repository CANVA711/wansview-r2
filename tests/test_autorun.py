"""Global autorun startup, persistence, scheduling and lifecycle checks."""
import asyncio
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

path=Path(__file__).resolve().parents[1]/'custom_components/wansview_r2/autorun.py'
spec=importlib.util.spec_from_file_location('autorun',path)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class Store:
    def __init__(self): self.data=None
    async def async_load(self): return self.data
    async def async_save(self,data): self.data=dict(data)

class Camera:
    def __init__(self):
        self.task=None
        self.calls=[]
        self.hold=asyncio.Event()
        self.battery=self
    async def start(self,run_seconds):
        self.calls.append(('start',run_seconds))
        self.task=asyncio.create_task(self.hold.wait())
        return True
    async def stop(self):
        self.calls.append('stop')
        self.hold.set()
        await self.task
    async def refresh(self): self.calls.append('battery')

class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_defaults_persistence_validation(self):
        store=Store(); a=module.Autorun(store)
        await a.load()
        self.assertFalse(a.values['autostart_at_startup'])
        self.assertEqual(a.values['autorun_every'],0)
        for key,value in [('autostart_at_startup',True),('autorun_duration',15),('autorun_every',2)]:
            await a.set(key,value)
        b=module.Autorun(store); await b.load()
        self.assertEqual(a.values,b.values)
        for key,value in [('autorun_every',-1),('autorun_every',float('nan')),('autorun_duration',0),('autorun_duration',1.5),('autostart_at_startup',1)]:
            with self.assertRaises(ValueError): await a.set(key,value)

    async def test_startup_and_no_overlap_and_battery_after_video(self):
        a=module.Autorun(Store()); cam=Camera()
        a.attach('one',cam); a.start(); await asyncio.sleep(0)
        self.assertEqual(cam.calls,[])
        await a.set('autostart_at_startup',True)
        a.attach('two',cam)
        await asyncio.sleep(0)
        a.launch('two'); a.launch('one')
        self.assertEqual(cam.calls,[('start',10)])
        cam.hold.set()
        for _ in range(5): await asyncio.sleep(0)
        self.assertEqual(cam.calls,[('start',10),'battery'])
        await a.close()

    async def test_periodic_zero_disable_and_unload_stops_owned(self):
        a=module.Autorun(Store()); cam=Camera(); a.attach('one',cam); a.start()
        self.assertIsNone(a.timer)
        real_sleep=asyncio.sleep
        gate=asyncio.Event(); waits=[]
        async def sleep(seconds):
            waits.append(seconds)
            await gate.wait()
            gate.clear()
        with patch.object(module.asyncio,'sleep',sleep):
            await a.set('autorun_every',2)
            await real_sleep(0)
            self.assertEqual(waits,[7200])
            gate.set()
            for _ in range(3): await real_sleep(0)
            self.assertEqual(cam.calls,[('start',10)])
            await a.set('autorun_every',0)
            self.assertIsNone(a.timer)
            await a.detach('one')
            self.assertEqual(cam.calls,[('start',10),'stop'])
            await a.close()

    async def test_existing_manual_session_is_untouched(self):
        a=module.Autorun(Store()); cam=Camera()
        cam.task=asyncio.create_task(cam.hold.wait())
        a.attach('one',cam); a.launch('one'); await asyncio.sleep(0)
        await a.close()
        self.assertEqual(cam.calls,[])
        self.assertFalse(cam.task.done())
        cam.hold.set(); await cam.task
