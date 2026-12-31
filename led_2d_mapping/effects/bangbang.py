import time
import cv2
import numpy as np
import random
import colorsys
from wledMapper import Mapper, preview

#The first fireworks: one ring after another, expanding from the middle
#bangbangv3.py has several rockets at once

#Use one CPU core for OpenCV, it is plenty for a picture this small
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

framesPerSecond = 40 #pictures sent to the LEDs per second
speed = 1.0 #how fast the rings grow, 1 is the original speed

#The rings are worked out in a 400 x 400 world, but drawn on a 200 x 200 picture.
#That is all the detail the LEDs can show, and the blur is four times cheaper
SIZE = 200
#The rings were tuned for about 95 steps per second, 100 steps per ring
STEPS_PER_SECOND = 95

pause = 1 / framesPerSecond
last = time.monotonic()
nextFrame = last
step = 100
while True:
    now = time.monotonic()
    step += min((now - last) * STEPS_PER_SECOND * speed, 10)
    last = now

    if step >= 100:
        step = 0
        hue = random.randint(0, 180)
        (r, g, b) = colorsys.hsv_to_rgb(hue / 255, 1, 1)
        (r, g, b) = (int(r * 255), int(g * 255), int(b * 255))

    image = np.zeros((SIZE, SIZE, 3), dtype='uint8')

    #Colored circle (OpenCV pictures are blue, green, red)
    #shift=1 halves position and radius, turning the 400 world into the 200 picture
    radius = int(step*5)
    if radius > 0:
        cv2.circle(image, (200, 200), radius, (b, g, r), 25, cv2.LINE_8, 1)

    blurred = cv2.GaussianBlur(image, (0,0), 5)
    preview("blur", blurred)
    wled.image(blurred, 100)

    #wait for the next frame, keeping time even when a frame takes longer
    nextFrame += pause
    wait = nextFrame - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    else:
        nextFrame = time.monotonic()
