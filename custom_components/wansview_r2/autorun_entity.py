"""Global configuration controls shared by all configured cameras."""
from homeassistant.const import EntityCategory

class AutorunEntity:
    _attr_should_poll=False
    _attr_entity_category=EntityCategory.CONFIG

    def __init__(self,autorun,key):
        self.autorun=autorun
        self.key=key
        self._attr_unique_id='wansviewr2_'+key
        self._attr_name='wansviewr2_'+key
        self.entity_id=self.entity_domain+'.wansviewr2_'+key

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.autorun.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda:self.autorun.listeners.discard(self.async_write_ha_state))
