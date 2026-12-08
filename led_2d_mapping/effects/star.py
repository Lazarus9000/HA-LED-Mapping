import math
import random
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview

#A big golden star slowly turning on a dark blue sky, gently pulsing, with small twinkles
#popping up around it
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
points = 5               #number of points on the star
starSize = 0.42          #how far the points reach, compared to the picture
inner = 0.45             #how deep the notches between the points go; smaller = spikier
secondsPerTurn = 12.0    #time for the star to turn once; negative turns the other way
pulse = 0.15             #how much the star grows and shrinks, 0 = not at all
starColor = (40, 190, 255)       #gold (blue, green, red, as OpenCV wants it)
centerColor = (170, 240, 255)    #the brighter middle of the star
sky = (30, 6, 2)                 #background color
twinkles = 18            #how many twinkles there are at a time
twinkleSize = 5          #radius of a twinkle in pixels
twinkleSeconds = (0.6, 1.6)      #how long a twinkle lasts, random within this range
twinkleColor = (255, 245, 225)   #cool white


class Twinkle:
    def __init__(self, t):
        self.new(t)
        self.born = t - random.uniform(0, self.life)     #so they do not all start together

    def new(self, t):
        self.x = random.randint(0, size - 1)
        self.y = random.randint(0, size - 1)
        self.born = t
        self.life = random.uniform(*twinkleSeconds)

    def draw(self, image, t):
        age = (t - self.born) / self.life
        if age >= 1:
            self.new(t)
            age = 0
        level = math.sin(age * math.pi) ** 2             #fades in and out
        color = tuple(int(c * level) for c in twinkleColor)
        #A round dot with a little cross through it, like a glint. The dot is what the LEDs
        #catch, the cross is too thin for most of them
        reach = int(twinkleSize * (1 + level))
        cv2.line(image, (self.x - reach, self.y), (self.x + reach, self.y), color, 2)
        cv2.line(image, (self.x, self.y - reach), (self.x, self.y + reach), color, 2)
        cv2.circle(image, (self.x, self.y), max(2, int(twinkleSize * (0.5 + 0.5 * level))), color, -1)


def starShape(radius, angle):
    #The corners of the star: outer and inner ones in turn, around the middle of the picture
    corners = []
    for i in range(points * 2):
        r = radius if i % 2 == 0 else radius * inner
        a = angle + i * math.pi / points
        corners.append((size / 2 + math.sin(a) * r, size / 2 - math.cos(a) * r))
    return np.array(corners, np.int32)


def show(image):
    preview("star", image)
    wled.image(image, brightness)


background = np.zeros((size, size, 3), np.uint8)
background[:] = sky
twinkleList = [Twinkle(0) for _ in range(twinkles)]

frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
while True:
    t = time.perf_counter() - start

    image = background.copy()
    angle = t / secondsPerTurn * 2 * math.pi
    radius = size * starSize * (1 + pulse * math.sin(t * 1.7))

    #A soft glow behind the star
    glow = np.zeros_like(image)
    cv2.fillPoly(glow, [starShape(radius * 1.15, angle)], tuple(int(c * 0.35) for c in starColor))
    image = cv2.add(image, cv2.GaussianBlur(glow, (0, 0), 9))
    #The star itself, with a brighter smaller star in the middle
    cv2.fillPoly(image, [starShape(radius, angle)], starColor, cv2.LINE_AA)
    cv2.fillPoly(image, [starShape(radius * 0.5, angle)], centerColor, cv2.LINE_AA)

    #Twinkles on top, added to what is there so they also sparkle on the star
    sparkle = np.zeros_like(image)
    for twinkle in twinkleList:
        twinkle.draw(sparkle, t)
    image = cv2.add(image, sparkle)

    image = cv2.GaussianBlur(image, (0, 0), 1.5, cv2.BORDER_DEFAULT)
    show(image)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
