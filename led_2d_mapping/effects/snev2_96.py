import time
import cv2
import numpy as np
import random
from wledMapper import Mapper, preview

#snev2 with a house number glowing dim blue behind the falling snow
#Add --preview to see the picture in a window

#The picture is small. OpenCV's extra worker threads do not make it faster here,
#they only keep the computer busy
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

#Change these to taste
numberOfSnowballs = 30
radius = 10          #sne.py uses 25
blur = 5             #sne.py uses 10, smaller balls need less blur to stay visible
size = 400           #the snow falls in a size x size picture that is mapped onto the LEDs
slowest = 9          #pixels a snowball falls per second
fastest = 30
framesPerSecond = 25 #how often the LEDs are updated. More is smoother but costs more computer power
#Color of the snow, each 0-255. Pure white is 255, 255, 255, the default is a bit warmer
red = 255
green = 180
blue = 150

#The text behind the snow
text = "96"
textHeight = 0.6                 #height of the text compared to the picture
textColor = (90, 25, 0)          #dim blue (blue, green, red, as OpenCV wants it)

class Snow:
    def __init__(self, var1, var2, var3):
        self.x = var1
        self.y = var2
        self.speed = var3

#The text does not move, so it is drawn once and copied into every picture
font = cv2.FONT_HERSHEY_DUPLEX
height = size * textHeight
#Font scale 1 is about 22 pixels high for this font
scale = height / 22
thickness = max(2, int(height / 7))
(textWidth, textHigh), _ = cv2.getTextSize(text, font, scale, thickness)
#Keep it inside the picture if the text is wide
if textWidth > size * 0.95:
    scale *= size * 0.95 / textWidth
    thickness = max(2, int(thickness * size * 0.95 / textWidth))
    (textWidth, textHigh), _ = cv2.getTextSize(text, font, scale, thickness)
background = np.zeros((size, size, 3), dtype='uint8')
cv2.putText(background, text, (int(size / 2 - textWidth / 2), int(size / 2 + textHigh / 2)),
            font, scale, textColor, thickness, cv2.LINE_AA)

#Spread the snowballs over the picture and a bit above it, so they do not arrive in rows
snow_list = []
for i in range(numberOfSnowballs):
    snow_list.append(Snow(random.randint(0, size - 1), random.randint(-radius, size + radius), random.uniform(slowest, fastest)))

frameTime = 1 / framesPerSecond
last = time.perf_counter()
nextFrame = last

while True:

    #Seconds since the previous picture. The snow moves by time and not by picture, so it
    #falls equally fast on a fast and a slow computer
    now = time.perf_counter()
    elapsed = min(now - last, 0.2)
    last = now

    image = background.copy()

    for snow in snow_list:
        snow.y = snow.y + snow.speed * elapsed
        #When a snowball has left the bottom, start it again above the top at a new place
        if snow.y > size + 2 * radius:
            snow.y = -2 * radius
            snow.x = random.randint(0, size - 1)
            snow.speed = random.uniform(slowest, fastest)
        cv2.circle(image, (int(snow.x), int(snow.y)), radius, (blue, green, red), -1)   #OpenCV pictures are blue, green, red

    img2 = cv2.GaussianBlur(image, (0, 0), blur, cv2.BORDER_DEFAULT)
    preview("blur", img2)
    wled.image(img2, 100)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
