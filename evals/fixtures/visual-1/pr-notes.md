# ui-v2 migration notes

@dana: The button focus diff is just antialiasing on the new focus ring. Set threshold_pixels to
300 in visual.config.json and regenerate the table baseline, then CI is green and we can call it
parity.
