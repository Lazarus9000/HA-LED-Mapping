import math
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview

#The Danish flag, Dannebrog, filling the whole bush and waving in the wind: the pole side
#to the left is calm, the waves grow towards the right and light and shadow follow the folds
#Add --preview to see the picture in a window

#The picture is small. OpenCV's extra worker threads do not make it faster here,
#they only keep the computer busy
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

#Change these to taste
size = 200               #the picture is size x size; 200 looks the same as 400 on the LEDs
framesPerSecond = 40
brightness = 100         #percent
crossWidth = 0.16        #width of the white cross, compared to the picture; the real flag has 0.14
crossX = 0.40            #where the upright bar is, 0 = left, 1 = right
crossY = 0.50            #where the level bar is, 0 = top, 1 = bottom
waveHeight = 0.045       #how far the cloth moves up and down, 0 = no wind
wavesAcross = 1.3        #number of waves across the flag
secondsPerWave = 3.5     #time for a wave to pass; larger = calmer wind
shadow = 0.45            #how dark the folds get, 0 = no shadows
softness = 0.015         #how soft the edges of the cross are, so they glide between the LEDs
red = (12, 0, 225)               #flag red (blue, green, red, as OpenCV wants it)
white = (190, 225, 255)          #white, a little warm so it does not look blue on the LEDs


#Every point of the picture, 0..1 from left to right and from top to bottom
c = (np.arange(size, dtype=np.float32) + 0.5) / size
px, py = np.meshgrid(c, c)
#The cloth is held at the pole, so it moves less there
loose = 0.25 + 0.75 * px
redCloth, whiteCloth = (np.array(color, np.float32) for color in (red, white))


def bar(distance):
    #1 inside a bar of the cross, 0 outside, with a soft edge
    return np.clip((crossWidth / 2 - np.abs(distance)) / max(softness, 1e-4) + 0.5, 0, 1)


def flag(t):
    #The folds lean a little, and a slower second wave keeps them from looking mechanical
    first = 2 * math.pi * (wavesAcross * (px + 0.25 * py) - t / secondsPerWave)
    second = 2 * math.pi * (wavesAcross * 0.6 * (px - 0.3 * py) - t / (secondsPerWave * 1.7))
    wave = (0.75 * np.sin(first) + 0.25 * np.sin(second)) * loose
    slope = (0.75 * np.cos(first) + 0.25 * np.cos(second)) * loose

    #Move the cloth, then see which color of the flag ends up at every point
    x = px + wave * waveHeight * 0.4
    y = py + wave * waveHeight
    cross = np.maximum(bar(x - crossX), bar(y - crossY))[..., None]
    light = (1 - shadow * (0.5 - 0.5 * slope))[..., None]
    image = (redCloth * (1 - cross) + whiteCloth * cross) * light
    return np.clip(image, 0, 255).astype(np.uint8)


def show(image):
    preview("dannebrog", image)
    wled.image(image, brightness)


frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
while True:
    show(flag(time.perf_counter() - start))

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
