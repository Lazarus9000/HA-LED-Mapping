import time
import cv2
import numpy as np
from wledMapper import Mapper, preview

#The first snow: six big snowballs falling at three speeds
#snev2.py has many smaller ones

#Use one CPU core for OpenCV, it is plenty for a picture this small
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

framesPerSecond = 40 #pictures sent to the LEDs per second
speed = 1.0 #how fast the snow falls, 1 is the original speed

#The snow falls in a 400 x 400 world, but is drawn on a 200 x 200 picture.
#That is all the detail the LEDs can show, and the blur is four times cheaper
WORLD = 400
SIZE = 200
#The snow was tuned for about 95 steps per second
STEPS_PER_SECOND = 95


class Snow:
    def __init__(self, x, y, speed):
        self.x = x
        self.y = y
        self.speed = speed

snow_list = [Snow(50, -1, 1), Snow(150, -100, 2), Snow(250, 100, 3),
             Snow(350, 500, 1), Snow(100, 250, 2), Snow(300, -200, 3)]

pause = 1 / framesPerSecond
last = time.monotonic()
nextFrame = last
while True:
    now = time.monotonic()
    steps = min((now - last) * STEPS_PER_SECOND * speed, 10)
    last = now

    image = np.zeros((SIZE, SIZE, 3), dtype='uint8')
    for snow in snow_list:
        snow.y += snow.speed*steps
        if snow.y > WORLD + 100:
            snow.y -= WORLD + 200
        #shift=1 halves position and radius, turning the 400 world into the 200 picture
        cv2.circle(image, (int(snow.x), int(snow.y)), 25, (255, 255, 255), -1, cv2.LINE_8, 1)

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
