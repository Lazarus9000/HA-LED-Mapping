import math
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview

#Northern lights: slow, wavy curtains of green and teal with a purple top, drifting sideways
#Add --preview to see the picture in a window

#The picture is small. OpenCV's extra worker threads do not make it faster here,
#they only keep the computer busy
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

#Change these to taste
size = 200               #the picture is size x size; 200 looks the same as 400 on the LEDs
framesPerSecond = 25
speed = 1.0              #overall speed of the movement, 1 = calm
brightness = 100         #percent
#Colors (blue, green, red, as OpenCV wants it)
coreColor = np.array([110, 255, 40], np.float32)     #green
edgeColor = np.array([170, 200, 0], np.float32)      #teal
topColor = np.array([170, 30, 140], np.float32)      #purple

#Each curtain: (waves across the picture, drift speed, height of its middle, how far it reaches)
curtains = [
    (1.3, 0.11, 0.72, 1.00),
    (2.1, -0.07, 0.55, 0.75),
    (0.8, 0.05, 0.88, 0.60),
]

x = np.linspace(0, 1, size, dtype=np.float32)[None, :]      #0..1 left to right
y = np.linspace(0, 1, size, dtype=np.float32)[:, None]      #0..1 top to bottom


def curtain(t, waves, drift, middle, strength, seed):
    #How bright the curtain is along x: waves that bend and drift over time
    phase = x * waves * 2 * math.pi + t * drift * 2 * math.pi + seed
    bend = np.sin(x * 3.1 + t * 0.13 + seed) * 1.6
    along = np.clip(np.sin(phase + bend) * 0.6 + 0.5, 0, 1) ** 2
    #The bottom edge of the curtain wanders up and down along x
    bottom = middle + 0.12 * np.sin(x * 5.0 - t * 0.21 + seed * 2) + 0.05 * np.sin(x * 13.0 + t * 0.37)
    #Sharp lower edge, long soft fade upwards, like real aurora
    below = np.exp(-((y - bottom) / 0.05) ** 2)
    above = np.exp(-((bottom - y) / 0.42) ** 2)
    vertical = np.where(y > bottom, below, above)
    #How high above the bottom edge a point is, 0..1, used for the color
    height = np.clip((bottom - y) / 0.6, 0, 1)
    return along * vertical * strength, height


def show(image):
    preview("aurora", image)
    wled.image(image, brightness)


frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
while True:
    t = (time.perf_counter() - start) * speed

    light = np.zeros((size, size), np.float32)
    colorHeight = np.zeros((size, size), np.float32)
    for i, (waves, drift, middle, strength) in enumerate(curtains):
        amount, height = curtain(t, waves, drift, middle, strength, seed=i * 1.7)
        light += amount
        colorHeight += amount * height
    #Average height of the light at each point decides the color: green low, purple high
    colorHeight = np.where(light > 1e-4, colorHeight / np.maximum(light, 1e-4), 0)
    #Slow overall breathing, so it feels alive
    light *= 0.8 + 0.2 * math.sin(t * 0.4)
    light = np.clip(light, 0, 1)

    h = colorHeight[..., None]
    low = coreColor * (1 - np.clip(h * 2, 0, 1)) + edgeColor * np.clip(h * 2, 0, 1)
    color = low * (1 - np.clip(h * 2 - 1, 0, 1)) + topColor * np.clip(h * 2 - 1, 0, 1)
    image = (color * light[..., None]).astype(np.uint8)
    image = cv2.GaussianBlur(image, (0, 0), 2, cv2.BORDER_DEFAULT)
    show(image)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
