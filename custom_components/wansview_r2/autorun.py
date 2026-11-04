"""Shared persisted settings and bounded automatic camera sessions."""
import asyncio
import logging
import math

DEFAULTS={'autostart_at_startup':False,'autorun_duration':10,'autorun_every':0}
LIMITS={'autorun_duration':(1,300),'autorun_every':(0,168)}
_LOGGER=logging.getLogger(__name__)

class Autorun:
    def __init__(self,store):
        self.store=store
        self.values=dict(DEFAULTS)
        self.managers={}
        self.listeners=set()
        self.tasks={}
        self.timer=None
        self.running=False
        self.closed=False

    async def load(self):
        saved=await self.store.async_load() or {}
        for key in DEFAULTS:
            try: self.values[key]=self.validate(key,saved.get(key,DEFAULTS[key]))
            except (TypeError,ValueError): pass

    @staticmethod
    def validate(key,value):
        if key=='autostart_at_startup':
            if not isinstance(value,bool): raise ValueError('ExpectedBoolean')
            return value
        low,high=LIMITS[key]
        if isinstance(value,bool): raise ValueError('ExpectedNumber')
        value=float(value)
        if not math.isfinite(value) or not low<=value<=high: raise ValueError('OutOfRange')
        if key=='autorun_duration' and value!=int(value): raise ValueError('ExpectedWholeSeconds')
        return value

    async def set(self,key,value):
        value=self.validate(key,value)
        updated={**self.values,key:value}
        await self.store.async_save(updated)
        self.values=updated
        if key=='autorun_every': self.reschedule()
        for listener in tuple(self.listeners): listener()

    def attach(self,entry_id,manager):
        self.managers[entry_id]=manager
        if self.running and self.values['autostart_at_startup']: self.launch(entry_id)

    async def detach(self,entry_id):
        self.managers.pop(entry_id,None)
        task=self.tasks.pop(entry_id,None)
        if task:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)

    def start(self):
        if self.running or self.closed: return
        self.running=True
        if self.values['autostart_at_startup']:
            for entry_id in self.managers: self.launch(entry_id)
        self.reschedule()

    def reschedule(self):
        if self.timer: self.timer.cancel()
        self.timer=None
        if self.running and not self.closed and self.values['autorun_every']>0:
            self.timer=asyncio.create_task(self._periodic())

    async def _periodic(self):
        while True:
            await asyncio.sleep(self.values['autorun_every']*3600)
            for entry_id in tuple(self.managers): self.launch(entry_id)

    def launch(self,entry_id):
        manager=self.managers[entry_id]
        if self.closed or entry_id in self.tasks: return
        if manager.task and not manager.task.done(): return
        task=asyncio.create_task(self._run(manager))
        self.tasks[entry_id]=task
        def done(completed):
            if self.tasks.get(entry_id) is completed: self.tasks.pop(entry_id,None)
        task.add_done_callback(done)

    async def _run(self,manager):
        owned=None
        try:
            # Recheck after scheduling so a manually started session wins.
            if manager.task and not manager.task.done(): return
            duration=self.values['autorun_duration']
            if not await manager.start(run_seconds=duration): return
            owned=manager.task
            if owned:
                try: await asyncio.wait_for(asyncio.shield(owned),duration+75)
                except asyncio.TimeoutError:
                    if manager.task is owned: await manager.stop()
            # Read cloud metadata after the wake/video cycle, never invent a new measurement time.
            await manager.battery.refresh()
        except asyncio.CancelledError:
            if owned is not None and manager.task is owned: await manager.stop()
            raise
        except Exception as error:
            _LOGGER.warning('Automatic camera refresh failed (%s)',type(error).__name__)

    async def close(self):
        self.closed=True
        if self.timer:
            self.timer.cancel()
            await asyncio.gather(self.timer,return_exceptions=True)
        for entry_id in tuple(self.managers): await self.detach(entry_id)
