"""Global autorun duration and interval controls."""
from homeassistant.components.number import NumberEntity, NumberMode
from . import DOMAIN
from .autorun_entity import AutorunEntity

async def async_setup_platform(hass,config,async_add_entities,discovery_info=None):
    autorun=hass.data[DOMAIN+'_autorun']
    async_add_entities([AutorunNumber(autorun,'autorun_duration'),
                        AutorunNumber(autorun,'autorun_every')])

class AutorunNumber(AutorunEntity,NumberEntity):
    entity_domain='number'
    _attr_mode=NumberMode.BOX

    def __init__(self,autorun,key):
        super().__init__(autorun,key)
        duration=key=='autorun_duration'
        self._attr_native_min_value=1 if duration else 0
        self._attr_native_max_value=300 if duration else 168
        self._attr_native_step=1 if duration else 0.25
        self._attr_native_unit_of_measurement='s' if duration else 'h'
        self._attr_icon='mdi:timer-outline' if duration else 'mdi:autorenew'

    @property
    def native_value(self): return self.autorun.values[self.key]

    async def async_set_native_value(self,value):
        await self.autorun.set(self.key,value)
