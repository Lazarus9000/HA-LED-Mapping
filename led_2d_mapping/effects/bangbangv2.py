import time
import cv2
import numpy as np
import random
import colorsys
from wledMapper import Mapper, preview

#Fireworks with a few rockets at once, bangbangv3.py is the same with eight

#Use one CPU core for OpenCV, it is plenty for a picture this small
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

framesPerSecond = 40 #pictures sent to the LEDs per second
speed = 1.0 #how fast the fireworks burn, 1 is the original speed
rockets = 4 #how many fireworks can be in the air at once

#The rockets live in a 400 x 400 world, but are drawn on a 200 x 200 picture.
#That is all the detail the LEDs can show, and the blur is four times cheaper
WORLD = 400
SIZE = 200
#The fireworks were tuned for about 48 steps per second
STEPS_PER_SECOND = 48


class Rocket:
    def __init__(self, var1, var2):
        self.xlimit = var1
        self.ylimit = var2
        self.reset()

    def reset(self):
        #whole numbers: newer Python versions refuse decimals in randrange
        self.x = random.randrange(int(self.xlimit*0.25), int(self.xlimit-self.xlimit*0.25))
        self.y = random.randrange(int(self.ylimit*0.25), int(self.ylimit-self.ylimit*0.25))
        self.scale = random.randrange(10,100)
        self.life = 100
        self.delay = random.randrange(5,80)
        #Set new color
        hue = random.randint(0, 180)
        (r, g, b) = colorsys.hsv_to_rgb(hue / 255, 1, 1)
        (self.r, self.g, self.b) = (int(r * 100), int(g * 100), int(b * 100))

    #steps can be a fraction, so the fireworks keep their speed whatever the frame rate
    def step(self, steps):
        if self.life < 0:
            self.x = -500
            self.delay -= steps
            if self.delay <= 0:
                self.reset()
        else:
            self.life -= 0.3*steps

    def draw(self, image):
        if self.life < 0:
            return
        radius = int((100-self.life)*self.scale/5)
        fade = max(self.life-85, 0)/100
        color = (int(self.b*fade), int(self.g*self.life*fade), int(self.r*self.life*fade))
        thickness = max(1, int((self.life/4+25)/2))
        #shift=1 halves position and radius, turning the 400 world into the 200 picture
        cv2.circle(image, (int(self.x), int(self.y)), radius, color, thickness, cv2.LINE_8, 1)


rocket_list = [Rocket(WORLD, WORLD) for _ in range(rockets)]

pause = 1 / framesPerSecond
last = time.monotonic()
nextFrame = last
while True:
    now = time.monotonic()
    steps = min((now - last) * STEPS_PER_SECOND * speed, 10)
    last = now

    image = np.zeros((SIZE, SIZE, 3), dtype='uint8')
    for rocket in rocket_list:
        rocket.draw(image)
        rocket.step(steps)

    blurred = cv2.GaussianBlur(image, (0,0), 5)
    preview("Background", image)
    preview("blur", blurred)
    wled.image(blurred, 100)

    #wait for the next frame, keeping time even when a frame takes longer
    nextFrame += pause
    wait = nextFrame - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    else:
        nextFrame = time.monotonic()
