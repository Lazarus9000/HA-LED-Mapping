import math
import random
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview

#A six-pointed ice star slowly turning: blue points with a white star in the middle, a soft
#shimmer running out along the points and a few quiet twinkles
#Add --preview to see the picture in a window

#The picture is small. OpenCV's extra worker threads do not make it faster here,
#they only keep the computer busy
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

#Change these to taste
size = 200               #the picture is size x size; 200 looks the same as 400 on the LEDs
framesPerSecond = 50
brightness = 100         #percent
crystalSize = 0.49       #how far the points reach, compared to the picture
inner = 0.40             #how deep the notches between the points go; smaller = spikier
whiteSize = 0.63         #size of the white star in the middle, compared to the blue one
secondsPerTurn = 36.0    #time for the crystal to turn once; negative turns the other way
pulse = 0.05             #how much the crystal grows and shrinks, 0 = not at all
shimmer = 0.25           #how dark the arms get between the waves of light, 0 = no shimmer
shimmerSeconds = 5.0     #time between the waves of light running out along the arms
frontColor = (255, 235, 200)     #icy white (blue, green, red, as OpenCV wants it)
backColor = (255, 120, 20)       #ice blue, the pattern behind the white
sky = (10, 2, 0)                 #background color
twinkles = 2             #how many twinkles there are at a time
twinkleSize = 5          #radius of a twinkle in pixels
twinkleSeconds = (1.2, 3.6)      #how long a twinkle lasts, random within this range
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
        cv2.circle(image, (self.x, self.y), max(2, int(twinkleSize * (0.5 + 0.5 * level))), color, -1)


def crystal(radius, angle):
    #The white front and the blue back of the crystal, each as a shape on black
    front = np.zeros((size, size), np.uint8)
    back = np.zeros((size, size), np.uint8)

    def fixed(x, y):
        #Positions in 1/16 of a pixel, so the slow turning is smooth
        return int(round(x * 16)), int(round(y * 16))

    def point(distance, direction):
        return size / 2 + math.sin(direction) * distance, size / 2 - math.cos(direction) * distance

    for shape, reach in ((back, radius), (front, radius * whiteSize)):
        #The corners of the star: outer and inner ones in turn
        corners = [fixed(*point(reach if i % 2 == 0 else reach * inner, angle + i * math.pi / 6)) for i in range(12)]
        cv2.fillPoly(shape, [np.array(corners, np.int32)], 255, cv2.LINE_AA, 4)
    return [cv2.GaussianBlur(shape, (0, 0), 1.5).astype(np.float32)[..., None] / 255 for shape in (front, back)]


def show(image):
    preview("snow crystal flower", image)
    wled.image(image, brightness)


#How far every point is from the middle, 0..1 at the edge of the picture
c = np.linspace(-1, 1, size, dtype=np.float32)
distance = np.sqrt(c[None, :] ** 2 + c[:, None] ** 2)
white, blue, background = (np.array(c, np.float32) for c in (frontColor, backColor, sky))
twinkleList = [Twinkle(0) for _ in range(twinkles)]

frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
while True:
    t = time.perf_counter() - start

    radius = size * crystalSize * (1 - pulse * (0.5 + 0.5 * math.sin(t * 0.9)))
    front, back = crystal(radius, t / secondsPerTurn * 2 * math.pi)
    #Waves of light running from the middle out to the tips
    wave = 0.5 + 0.5 * np.cos((distance - t / shimmerSeconds) * 2 * math.pi)
    light = (1 - shimmer * (1 - wave))[..., None]
    image = background * (1 - back) + blue * light * back
    image = image * (1 - front) + white * light * front
    image = np.clip(image, 0, 255).astype(np.uint8)

    sparkle = np.zeros_like(image)
    for twinkle in twinkleList:
        twinkle.draw(sparkle, t)
    image = cv2.add(image, cv2.GaussianBlur(sparkle, (0, 0), 1.5))
    show(image)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
