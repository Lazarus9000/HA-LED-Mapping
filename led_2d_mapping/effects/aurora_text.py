import glob
import math
import os
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview, arguments

#Northern lights with a message scrolling across on top. The aurora is darkened just around
#the letters, so the text stays easy to read. Letters like æ, ø and å work too
#Start with a message to show something else:  python aurora_text.py "Godt nytår"
#Add --preview to see the picture in a window

#The picture is small. OpenCV's extra worker threads do not make it faster here,
#they only keep the computer busy
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

#Change these to taste
message = "Glædelig jul til alle"
size = 200               #the picture is size x size; 200 looks the same as 400 on the LEDs
framesPerSecond = 25
brightness = 100         #percent
textSpeed = 70           #pixels per second the text moves; the picture is 200 wide
textHeight = 0.6         #height of the letters compared to the picture
gap = 0.8                #empty space between the end of the message and the next round, in pictures
textColor = (150, 215, 255)      #warm white-gold (blue, green, red, as OpenCV wants it)
auroraSpeed = 1.0        #speed of the northern lights, 1 = calm
auroraBrightness = 0.7   #the aurora behind the text, 1 = as bright as the aurora effect
#Aurora colors (blue, green, red)
coreColor = (110, 255, 40)       #green
edgeColor = (170, 200, 0)        #teal
topColor = (170, 30, 140)        #purple

#Each curtain: (waves across the picture, drift speed, height of its middle, how far it reaches)
curtains = [
    (1.3, 0.11, 0.72, 1.00),
    (2.1, -0.07, 0.55, 0.75),
    (0.8, 0.05, 0.88, 0.60),
]

if arguments():
    message = " ".join(arguments())

#Bold fonts that know æ, ø and å: the add-on's, then common Linux and Windows ones
FONTS = ["/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "C:/Windows/Fonts/arialbd.ttf",
         "C:/Windows/Fonts/segoeuib.ttf"]

x = np.linspace(0, 1, size, dtype=np.float32)[None, :]      #0..1 left to right
y = np.linspace(0, 1, size, dtype=np.float32)[:, None]      #0..1 top to bottom
core = np.array(coreColor, np.float32)
edge = np.array(edgeColor, np.float32)
top = np.array(topColor, np.float32)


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


def aurora(t):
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
    light = np.clip(light, 0, 1) * auroraBrightness
    h = colorHeight[..., None]
    low = core * (1 - np.clip(h * 2, 0, 1)) + edge * np.clip(h * 2, 0, 1)
    color = low * (1 - np.clip(h * 2 - 1, 0, 1)) + top * np.clip(h * 2 - 1, 0, 1)
    return color * light[..., None]


def textMask(text, height):
    #The message as white letters on black, one picture high and as wide as it needs
    try:
        from PIL import Image, ImageDraw, ImageFont
        found = FONTS + glob.glob("/usr/share/fonts/**/DejaVuSans-Bold.ttf", recursive=True)
        path = next(f for f in found if os.path.exists(f))
        font = ImageFont.truetype(path, 100)
        box = font.getbbox("ÆÅgj")
        font = ImageFont.truetype(path, max(8, int(100 * height / (box[3] - box[1]))))
        box = font.getbbox("ÆÅgj")
        canvas = Image.new("L", (int(font.getlength(text)) + 2, size))
        ImageDraw.Draw(canvas).text((0, (size - (box[3] - box[1])) / 2 - box[1]), text, font=font, fill=255)
        return np.array(canvas)
    except (ImportError, OSError, StopIteration):
        #Without Pillow: OpenCV's own font has no æ, ø and å, so write them out
        for a, b in (("æ", "ae"), ("ø", "oe"), ("å", "aa"), ("Æ", "AE"), ("Ø", "OE"), ("Å", "AA")):
            text = text.replace(a, b)
        font, scale, thickness = cv2.FONT_HERSHEY_DUPLEX, height / 30, max(2, int(height / 8))
        (width, high), _ = cv2.getTextSize(text, font, scale, thickness)
        mask = np.zeros((size, width + 4), np.uint8)
        cv2.putText(mask, text, (0, int(size / 2 + high / 2)), font, scale, 255, thickness, cv2.LINE_AA)
        return mask


#The message starts just right of the picture and scrolls until it has left on the left.
#One round is the picture, the message and the gap
strip = np.hstack([np.zeros((size, size), np.uint8), textMask(message, size * textHeight),
                   np.zeros((size, int(size * gap)), np.uint8)])
loopLength = strip.shape[1] - size
#Add the start again at the end, so the window can always be cut out in one piece
strip = np.hstack([strip, strip[:, :size + 2]]).astype(np.float32) / 255
#A wider, soft version of the letters: the dark halo that keeps the aurora away from them
halo = np.clip(cv2.GaussianBlur(cv2.dilate(strip, np.ones((7, 7), np.uint8)), (0, 0), 4) * 1.5, 0, 1)
letterColor = np.array(textColor, np.float32)


def show(image):
    preview("aurora text", image)
    wled.image(image, brightness)


frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
while True:
    t = time.perf_counter() - start

    #Cut the visible part of the text out, also moving by parts of a pixel so it glides
    offset = (t * textSpeed) % loopLength
    whole = int(offset)
    shift = np.float32([[1, 0, -(offset - whole)], [0, 1, 0]])
    letters = cv2.warpAffine(strip[:, whole:whole + size + 1], shift, (size, size))[..., None]
    around = cv2.warpAffine(halo[:, whole:whole + size + 1], shift, (size, size))[..., None]

    image = aurora(t * auroraSpeed) * (1 - 0.9 * around) + letterColor * letters
    image = np.clip(image, 0, 255).astype(np.uint8)
    image = cv2.GaussianBlur(image, (0, 0), 1.5, cv2.BORDER_DEFAULT)
    show(image)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
