import math
import random
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview

#A dark blue night sky with twinkling stars, and now and then a shooting star streaking
#across with a sparkling trail. Sometimes several come at once
#Add --preview to see the picture in a window

#The picture is small. OpenCV's extra worker threads do not make it faster here,
#they only keep the computer busy
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

#Change these to taste
size = 200               #the picture is size x size; 200 looks the same as 400 on the LEDs
framesPerSecond = 25
brightness = 100         #percent
stars = 35               #twinkling background stars
secondsBetween = (2.0, 6.0)      #pause between shooting stars, random within this range
burstChance = 0.2        #chance that a shower of several shooting stars comes instead of one
sky = (40, 8, 2)         #night sky color (blue, green, red, as OpenCV wants it)
starColor = (150, 220, 255)      #warm yellow-white
starSize = 4                     #radius of the twinkling stars in pixels
cometColor = (255, 245, 230)
sparkColors = [(255, 220, 160), (180, 220, 255), (120, 200, 255), (255, 255, 255)]


class Star:
    def __init__(self):
        self.x = random.randint(0, size - 1)
        self.y = random.randint(0, size - 1)
        self.speed = random.uniform(0.6, 1.8)        #twinkles per second
        self.phase = random.uniform(0, 2 * math.pi)
        self.level = random.uniform(0.25, 0.6)

    def draw(self, image, t):
        twinkle = 0.55 + 0.45 * math.sin(t * self.speed * 2 * math.pi + self.phase)
        level = self.level * twinkle
        cv2.circle(image, (self.x, self.y), starSize, tuple(int(c * level) for c in starColor), -1)


class Comet:
    def __init__(self, t):
        self.start = t
        #Enter at the top or a side, heading down across the bush
        fromLeft = random.random() < 0.5
        self.x0 = random.uniform(-20, size * 0.5) if fromLeft else random.uniform(size * 0.5, size + 20)
        self.y0 = random.uniform(-20, size * 0.3)
        angle = random.uniform(math.radians(20), math.radians(45))
        speed = random.uniform(150, 230)                   #pixels per second
        self.vx = math.cos(angle) * speed * (1 if fromLeft else -1)
        self.vy = math.sin(angle) * speed
        self.length = random.uniform(0.25, 0.4)            #trail length in seconds of travel
        self.life = (size * 1.6) / speed                   #until well off the picture
        self.sparks = []

    def done(self, t):
        return t - self.start > self.life + 1.0 and not self.sparks

    def draw(self, image, t):
        age = t - self.start
        if age <= self.life:
            #The trail: fading dots behind the head
            steps = 14
            for k in range(steps, -1, -1):
                back = self.length * k / steps
                a = age - back
                if a < 0:
                    continue
                x, y = self.x0 + self.vx * a, self.y0 + self.vy * a
                fade = (1 - k / steps) ** 1.6
                radius = max(2, int(5 * (1 - k / steps) + 2))
                cv2.circle(image, (int(x), int(y)), radius, tuple(int(c * fade) for c in cometColor), -1)
            #Drop a few sparks from the head
            hx, hy = self.x0 + self.vx * age, self.y0 + self.vy * age
            for _ in range(2):
                self.sparks.append([hx, hy, random.uniform(-15, 15), random.uniform(-5, 25), t,
                                    random.uniform(0.5, 1.0), random.choice(sparkColors)])
        #The sparks drift down a little and fade out
        alive = []
        for spark in self.sparks:
            x, y, vx, vy, born, life, color = spark
            a = t - born
            if a > life:
                continue
            fade = (1 - a / life) ** 1.5 * (0.5 + 0.5 * random.random())     #a bit of glitter
            cv2.circle(image, (int(x + vx * a), int(y + vy * a + 20 * a * a)), 2,
                       tuple(int(c * fade) for c in color), -1)
            alive.append(spark)
        self.sparks = alive


def show(image):
    preview("shooting stars", image)
    wled.image(image, brightness)


background = np.zeros((size, size, 3), np.uint8)
background[:] = sky
starList = [Star() for _ in range(stars)]
comets = []

frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
nextComet = 1.0
while True:
    t = time.perf_counter() - start

    if t >= nextComet:
        count = random.randint(3, 5) if random.random() < burstChance else 1
        for i in range(count):
            comets.append(Comet(t + i * random.uniform(0.15, 0.5)))
        nextComet = t + random.uniform(*secondsBetween) + (1.5 if count > 1 else 0)

    image = background.copy()
    for star in starList:
        star.draw(image, t)
    for comet in comets:
        if t >= comet.start:
            comet.draw(image, t)
    comets = [c for c in comets if not c.done(t)]

    image = cv2.GaussianBlur(image, (0, 0), 2, cv2.BORDER_DEFAULT)
    show(image)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
