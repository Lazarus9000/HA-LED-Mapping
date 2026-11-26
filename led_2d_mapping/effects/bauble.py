import math
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview

#The bush as one giant Christmas bauble: red and gold stripes curving around a slowly
#turning sphere, with a glint of light sweeping across it now and then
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
stripes = 6              #number of red and gold stripe pairs around the bauble
twist = 1.2              #how much the stripes curve; 0 = straight up and down
secondsPerTurn = 24      #time for the bauble to turn once
glintEvery = 6.0         #seconds between glints
glintSeconds = 1.6       #how long a glint takes to cross
#Colors (blue, green, red, as OpenCV wants it)
stripeA = np.array([20, 20, 210], np.float32)        #red
stripeB = np.array([30, 170, 255], np.float32)       #gold

#Every point of the picture as a point on a sphere, seen from the front
c = np.linspace(-1, 1, size, dtype=np.float32)
px, py = np.meshgrid(c, c)
r = np.minimum(np.sqrt(px ** 2 + py ** 2), 0.999)    #outside the circle: treated as the edge
pz = np.sqrt(1 - r ** 2)
#Scale so the points outside the circle (the corners) keep the edge's look
scale = np.where(np.sqrt(px ** 2 + py ** 2) > 0.999, 0.999 / np.maximum(np.sqrt(px ** 2 + py ** 2), 1e-6), 1)
sx, sy = px * scale, py * scale
longitude = np.arctan2(sx, pz)                       #around the vertical axis
latitude = np.arcsin(np.clip(sy, -1, 1))             #up and down
#Light from the upper left: rounder look, brighter towards the front
shade = np.clip(0.55 + 0.45 * (pz * 0.8 - sx * 0.25 - sy * 0.35), 0.25, 1)[..., None]


def show(image):
    preview("bauble", image)
    wled.image(image, brightness)


frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
while True:
    t = time.perf_counter() - start

    turn = t / secondsPerTurn * 2 * math.pi
    stripe = np.sin((longitude + turn) * stripes + latitude * twist * stripes)
    #Soft edges between the stripes, so they glide instead of hop between LEDs
    mix = np.clip(stripe * 2.5 * 0.5 + 0.5, 0, 1)[..., None]
    color = stripeA * mix + stripeB * (1 - mix)
    image = color * shade

    #The glint: a band of white light sweeping diagonally across the front
    inCycle = t % glintEvery
    if inCycle < glintSeconds:
        progress = inCycle / glintSeconds
        position = -1.6 + progress * 3.2                     #from upper left to lower right
        distance = (px + py) / math.sqrt(2) - position
        strength = math.sin(progress * math.pi)              #fades in and out
        glint = np.exp(-(distance / 0.18) ** 2) * strength * (np.sqrt(px ** 2 + py ** 2) < 1.02)
        image = image + glint[..., None] * 230

    image = np.clip(image, 0, 255).astype(np.uint8)
    image = cv2.GaussianBlur(image, (0, 0), 2, cv2.BORDER_DEFAULT)
    show(image)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
