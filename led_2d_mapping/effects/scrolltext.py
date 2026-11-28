import glob
import os
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview, arguments

#A message scrolling across the LEDs from right to left, over and over, each letter in
#Christmas colors. Letters like æ, ø and å work too
#Start with a message to show something else:  python scrolltext.py "Happy new year"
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
speed = 70               #pixels per second; the picture is 200 wide, so 70 is about 3 seconds across
textHeight = 0.7         #height of the letters compared to the picture
gap = 0.6                #empty space between the end of the message and the next round, in pictures
#Letter colors, used in turn (blue, green, red, as OpenCV wants it)
colors = [(30, 30, 230), (40, 200, 40), (30, 180, 255)]      #red, green, gold

if arguments():
    message = " ".join(arguments())

#Bold fonts that know æ, ø and å: the add-on's, then common Linux and Windows ones
FONTS = ["/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "C:/Windows/Fonts/arialbd.ttf",
         "C:/Windows/Fonts/segoeuib.ttf"]


def renderWithPillow(text, height):
    from PIL import Image, ImageDraw, ImageFont
    found = FONTS + glob.glob("/usr/share/fonts/**/DejaVuSans-Bold.ttf", recursive=True)
    path = next((f for f in found if os.path.exists(f)), None)
    if path is None:
        raise OSError("no font")
    font = ImageFont.truetype(path, 100)
    #Scale the font so the capital letters and the descenders fill the wanted height
    top, bottom = font.getbbox("ÆÅgj")[1], font.getbbox("ÆÅgj")[3]
    font = ImageFont.truetype(path, max(8, int(100 * height / (bottom - top))))
    top, bottom = font.getbbox("ÆÅgj")[1], font.getbbox("ÆÅgj")[3]
    width = int(font.getlength(text)) + 2
    strip = np.zeros((size, width, 3), np.uint8)
    canvas = Image.fromarray(strip)
    draw = ImageDraw.Draw(canvas)
    y = (size - (bottom - top)) / 2 - top
    letter = 0
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        b, g, r = colors[letter % len(colors)]
        draw.text((font.getlength(text[:i]), y), ch, font=font, fill=(b, g, r))
        letter += 1
    return np.array(canvas)


def renderWithOpenCV(text, height):
    #Fallback without Pillow: OpenCV's own font has no æ, ø and å, so write them out
    for a, b in (("æ", "ae"), ("ø", "oe"), ("å", "aa"), ("Æ", "AE"), ("Ø", "OE"), ("Å", "AA")):
        text = text.replace(a, b)
    font = cv2.FONT_HERSHEY_DUPLEX
    scale = height / 30
    thickness = max(2, int(height / 8))
    (width, high), _ = cv2.getTextSize(text, font, scale, thickness)
    strip = np.zeros((size, width + 4, 3), np.uint8)
    x, letter = 0, 0
    for ch in text:
        if ch != " ":
            cv2.putText(strip, ch, (x, int(size / 2 + high / 2)), font, scale,
                        colors[letter % len(colors)], thickness, cv2.LINE_AA)
            letter += 1
        x += cv2.getTextSize(ch, font, scale, thickness)[0][0]
    return strip


try:
    text = renderWithPillow(message, size * textHeight)
except (ImportError, OSError):
    text = renderWithOpenCV(message, size * textHeight)

#The message starts just right of the picture and scrolls until it has left on the left.
#One round is the picture, the message and the gap
blank = np.zeros((size, size, 3), np.uint8)
spacing = np.zeros((size, int(size * gap), 3), np.uint8)
strip = np.hstack([blank, text, spacing])
loopLength = strip.shape[1] - size
#Add the start again at the end, so the window can always be cut out in one piece
strip = np.hstack([strip, strip[:, :size + 2]])


def show(image):
    preview("scrolling text", image)
    wled.image(image, brightness)


frameTime = 1 / framesPerSecond
start = time.perf_counter()
nextFrame = start
while True:
    t = time.perf_counter() - start

    offset = (t * speed) % loopLength
    whole = int(offset)
    #Move by the part of a pixel as well, so the letters glide instead of hop between LEDs
    window = strip[:, whole:whole + size + 1]
    shift = np.float32([[1, 0, -(offset - whole)], [0, 1, 0]])
    image = cv2.warpAffine(window, shift, (size, size))
    image = cv2.GaussianBlur(image, (0, 0), 1.5, cv2.BORDER_DEFAULT)
    show(image)

    #Wait until it is time for the next picture
    nextFrame = nextFrame + frameTime
    pause = nextFrame - time.perf_counter()
    if pause > 0:
        time.sleep(pause)
    else:
        nextFrame = time.perf_counter()
