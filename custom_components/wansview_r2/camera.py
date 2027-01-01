"""Camera: live starts when opened, stops when closed, cached stills, no polling wakeups."""
import asyncio
from datetime import datetime,timezone
from homeassistant.components.camera import Camera,CameraEntityFeature
from . import DOMAIN
from .controller import LIVE_SECONDS
from .entity import DeviceMixin

async def async_setup_entry(hass,entry,async_add_entities):
    controller,_=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([R2Camera(controller)])

class R2Camera(DeviceMixin,Camera):
    _attr_name=None
    _attr_supported_features=CameraEntityFeature.STREAM
    _attr_use_stream_for_stills=False

    def __init__(self,controller):
        super().__init__()
        self.setup_device(controller,'camera')

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.controller.listen(self._drop_finished_stream))

    def _drop_finished_stream(self):
        # The lease is over: stop Home Assistant's reader so the next opening starts afresh.
        if self.controller.status in ('idle','error') and self.stream:
            stream,self.stream=self.stream,None
            self.hass.async_create_task(stream.stop())

    @property
    def available(self):
        # A finished live must not grey out the camera.
        return True

    async def async_create_stream(self):
        # Called when someone opens the camera: connect to it if needed.
        c=self.controller
        if not c.active or c._capture_only:
            await c.start()
        try:
            await asyncio.wait_for(c.ready.wait(),30)
        except asyncio.TimeoutError:
            return None
        if not c.active or c.status!='streaming':
            return None
        return await super().async_create_stream()

    @property
    def is_on(self):
        # Software stream leases do not power off the physical camera or its cached image.
        return True

    @property
    def is_streaming(self):
        return self.controller.active and self.controller.status=='streaming'

    async def async_camera_image(self,width=None,height=None):
        return self.controller.jpeg

    async def stream_source(self):
        if self.controller.active and not self.controller._capture_only:
            return self.controller.stream_url
        return None

    async def async_turn_on(self):
        await self.controller.start()

    async def async_turn_off(self):
        await self.controller.stop()

    @property
    def extra_state_attributes(self):
        c=self.controller
        return {'connection_state':c.status,'last_error':c.error,
            'connection_attempts':c.stats.get('attempts',0),'frames_received':c.stats.get('frames',0),
            'received_bytes':c.stats.get('bytes',0), 'codec':c.stats.get('codec'),
            'image_time':datetime.fromtimestamp(c.last_image,timezone.utc).isoformat() if c.last_image else None,
            'cloud_hostname':c.stats.get('cloud_hostname'), 'maximum_live_seconds':LIVE_SECONDS,
            'relays_ready':c.stats.get('relays_ready',0),'relay_offers':c.stats.get('relay_offers',0),
            'camera_joined':c.stats.get('camera_joined',False),'authenticated':c.stats.get('authenticated',False),
            'wakeup_error':c.stats.get('wakeup_error')}
