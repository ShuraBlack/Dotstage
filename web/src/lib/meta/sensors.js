// UI metadata for the built-in "sensors" mod (format: see the end of lib/meta.js)
import { Footprints, SunDim, Thermometer } from '@lucide/svelte'

export default {
  label: 'Sensors',
  cat: 'Smart home & system',
  services: {
    bme280: { label: 'Climate sensor', icon: Thermometer, desc: 'Temperature, humidity and pressure from a BME280/BMP280 on the Pi' },
    light_sensor: { label: 'Light sensor', icon: SunDim, desc: 'Ambient light from a BH1750, optionally sets the brightness' },
    motion: { label: 'Motion sensor', icon: Footprints, desc: 'PIR sensor: display off when nobody is around, on again at motion' },
  },
  fields: {
    i2c_bus: ['I²C bus', 'Sensor', '1 on every current Pi'],
    i2c_address: ['I²C address', 'Sensor'],
    temp_offset: ['Temperature offset', 'Sensor', '°C added to the measured value, e.g. -1.5 when the sensor sits next to the warm matrix'],
    altitude: ['Altitude', 'Sensor', 'Meters above sea level; shows the pressure at sea level like weather services. 0 = as measured'],
    auto_brightness: ['Auto brightness', 'Brightness', 'Sets the matrix brightness from the light level (not saved)'],
    lux_min: ['Lux min', 'Brightness', 'At this light level and below: the lowest brightness'],
    lux_max: ['Lux max', 'Brightness', 'At this light level and above: the highest brightness'],
    brightness_min: ['Lowest brightness', 'Brightness'],
    brightness_max: ['Highest brightness', 'Brightness'],
    gpio_pin: ['GPIO pin', 'Sensor', 'BCM number of the pin with the sensor output; with one matrix chain GPIO 19 is usually free'],
    off_after: ['Off after (min)', 'Display', 'Minutes without motion until the display turns off'],
  },
}
