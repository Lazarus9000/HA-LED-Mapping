import colorsys
import json
import math
import queue
import random
import time
import cv2
import numpy as np
from wledMapper import Mapper, preview, listen

#Fireworks on command: each button on the Hue dimmer remote fires its own kind
#  I (on)        a peony: a big round burst in one random color
#  bright (up)   a golden willow: slow gold sparks that hang, droop and glitter
#  dim (down)    a rainbow ring: a perfect ring in all colors around a white core
#  O (off)       a finale: five bursts in quick succession all over the bush
#Press as often as you like, the bursts are added on top of each other.
#When nobody has pressed for two minutes, fireworks go off on their own now and then,
#until the next press.
#The remote is read straight from Zigbee2MQTT, without going through Home Assistant,
#and a press is drawn the moment it arrives, so the LEDs answer within a few hundredths
#of a second

#The picture is small. OpenCV's extra worker threads do not make it faster here,
#they only keep the computer busy
cv2.setNumThreads(1)

#WLED address, calibration and number of LEDs come from the add-on, see wledMapper.py
wled = Mapper.fromSettings()

#Change these to taste
remoteTopic = "zigbee2mqtt/0x00178801020d775e"   #the remote's topic in Zigbee2MQTT
framesPerSecond = 50
brightness = 100         #percent
sparks = 180             #sparks in one burst
burstSpeed = 125         #how fast the sparks fly out, in pixels per second
gravity = 45             #how fast the sparks fall, in pixels per second per second
trailSeconds = 0.10      #how long the sparks leave a trail
sparkSize = 2.5          #how big a spark looks
idleSeconds = 120        #after this many seconds without a press, fireworks go off on their own, 0 = never
idleGap = (4.0, 10.0)    #seconds between those fireworks, random within this range

#The picture is SIZE x SIZE, all the detail the LEDs can show
SIZE = 200
#The four buttons, as Zigbee2MQTT names them, and the firework each one fires
BUTTONS = {"on": "peony", "up": "willow", "down": "ring", "off": "finale"}


def bgr(hue, saturation=1.0):
    r, g, b = colorsys.hsv_to_rgb(hue % 1.0, saturation, 1.0)
    return (b * 255, g * 255, r * 255)

#All sparks live in a few numpy arrays, so moving and drawing them is one step for all
FIELDS = ("x", "y", "vx", "vy", "age", "life", "drag", "glitter", "b", "g", "r")
sparkData = {name: np.zeros(0, np.float32) for name in FIELDS}
flashes = []             #[x, y, age, color] - the bright pop at the start of a burst
waiting = []             #(time, kind, x, y) - bursts of a finale that are still to come


def addSparks(x, y, angles, speeds, life, drag, glitter, colors):
    count = len(angles)
    new = {
        "x": np.full(count, x), "y": np.full(count, y),
        "vx": np.cos(angles) * speeds, "vy": np.sin(angles) * speeds,
        "age": np.zeros(count), "life": life, "drag": np.full(count, drag),
        "glitter": np.full(count, glitter),
        "b": colors[:, 0], "g": colors[:, 1], "r": colors[:, 2],
    }
    for name in FIELDS:
        sparkData[name] = np.concatenate([sparkData[name], np.asarray(new[name], np.float32)])


def burst(kind, x=None, y=None):
    if x is None:
        x = random.uniform(0.35, 0.65) * SIZE
        y = random.uniform(0.3, 0.55) * SIZE
    if kind == "peony":
        color = bgr(random.random(), random.uniform(0.7, 1.0))
        angles = np.random.uniform(0, 2 * math.pi, sparks)
        speeds = burstSpeed * np.sqrt(np.random.uniform(0.4, 1.0, sparks))
        addSparks(x, y, angles, speeds, np.random.uniform(1.4, 2.0, sparks), 1.1, 0,
                  np.tile(color, (sparks, 1)))
        flashes.append([x, y, 0.0, color])
    elif kind == "willow":
        count = sparks
        angles = np.random.uniform(0, 2 * math.pi, count)
        speeds = burstSpeed * 0.75 * np.sqrt(np.random.uniform(0.3, 1.0, count))
        gold = np.array([(40, 170, 255), (90, 210, 255), (20, 120, 255)])
        addSparks(x, y, angles, speeds, np.random.uniform(2.6, 3.4, count), 1.5, 1,
                  gold[np.random.randint(0, 3, count)])
        flashes.append([x, y, 0.0, (150, 230, 255)])
    elif kind == "ring":
        count = int(sparks * 0.7)
        angles = np.linspace(0, 2 * math.pi, count, endpoint=False)
        colors = np.array([bgr(a / (2 * math.pi)) for a in angles])
        addSparks(x, y, angles, np.full(count, burstSpeed), np.full(count, 1.7), 1.0, 0, colors)
        inner = int(sparks * 0.3)
        angles = np.random.uniform(0, 2 * math.pi, inner)
        addSparks(x, y, angles, burstSpeed * 0.45 * np.random.uniform(0.6, 1.0, inner),
                  np.random.uniform(0.8, 1.2, inner), 1.0, 1, np.tile((255, 255, 255), (inner, 1)))
        flashes.append([x, y, 0.0, (255, 255, 255)])
    elif kind == "finale":
        #the first one now, so the press is seen at once, the rest soon after
        start = time.monotonic()
        spots = [(random.uniform(0.25, 0.75) * SIZE, random.uniform(0.25, 0.6) * SIZE) for _ in range(5)]
        burst(random.choice(["peony", "peony", "ring"]), *spots[0])
        for i, (sx, sy) in enumerate(spots[1:], 1):
            waiting.append((start + i * random.uniform(0.15, 0.25), random.choice(["peony", "willow", "ring"]), sx, sy))


def move(dt):
    s = sparkData
    s["age"] += dt
    slow = np.exp(-s["drag"] * dt)
    s["vx"] *= slow
    s["vy"] = s["vy"] * slow + gravity * dt
    s["x"] += s["vx"] * dt
    s["y"] += s["vy"] * dt
    keep = (s["age"] < s["life"]) & (s["y"] < SIZE + 10) & (s["x"] > -10) & (s["x"] < SIZE + 10)
    if not keep.all():
        for name in FIELDS:
            s[name] = s[name][keep]


#Each spark is dropped on the picture as a single dot and the dots are then blurred into
#soft round sparks. A dot loses most of its light in the blur, which GAIN makes up for
GAIN = 2 * math.pi * sparkSize * sparkSize * 0.9

def draw(canvas, dt):
    s = sparkData
    dots = np.zeros((SIZE, SIZE, 3), np.float32)
    if len(s["x"]):
        level = (1 - s["age"] / s["life"]) ** 1.5
        #glittering sparks flicker in their second half
        flicker = np.where((s["glitter"] > 0) & (s["age"] > 0.4 * s["life"]),
                           np.random.random(len(level)) < 0.45, True)
        level = level * flicker * GAIN
        inside = (s["x"] >= 0) & (s["x"] < SIZE) & (s["y"] >= 0) & (s["y"] < SIZE)
        cols = s["x"][inside].astype(int)
        rows = s["y"][inside].astype(int)
        light = np.stack([s["b"], s["g"], s["r"]], axis=1)[inside] * level[inside, None]
        np.add.at(dots, (rows, cols), light)
    #the pop: a bright blob that is gone within a sixth of a second
    for flash in flashes:
        level = max(0.0, 1 - flash[2] / 0.16)
        color = tuple(c * level * GAIN * 0.12 for c in flash[3])
        cv2.circle(dots, (int(flash[0]), int(flash[1])), int(8 + 40 * flash[2]), color, -1)
        flash[2] += dt
    flashes[:] = [f for f in flashes if f[2] < 0.16]
    canvas *= math.exp(-dt / trailSeconds)
    canvas += cv2.GaussianBlur(dots, (0, 0), sparkSize)


#The remote: Zigbee2MQTT sends {"action": "on_press"} and so on. Only the press counts,
#not the release or holding the button, so the burst comes the moment it is pressed
presses = queue.Queue()

def remoteMessage(text):
    try:
        action = json.loads(text).get("action") or ""
    except (ValueError, AttributeError):
        return
    action = action.replace("-", "_")
    button, _, what = action.partition("_")
    if what == "press" and button in BUTTONS:
        presses.put(BUTTONS[button])

if not listen(remoteTopic, remoteMessage):
    print("No MQTT broker, the remote cannot be heard", flush=True)

canvas = np.zeros((SIZE, SIZE, 3), np.float32)
pause = 1 / framesPerSecond
last = time.monotonic()
lastPress = last
nextIdle = 0
nextFrame = last
pressed = []
while True:
    now = time.monotonic()
    dt = min(now - last, 0.1)
    last = now

    while True:
        try:
            pressed.append(presses.get_nowait())
        except queue.Empty:
            break
    for kind in pressed:
        burst(kind)
        lastPress = now
        nextIdle = 0
    pressed.clear()
    #Nobody has pressed for a while: fire one now and then, the finale only seldom
    if idleSeconds and now - lastPress > idleSeconds and now >= nextIdle:
        burst(random.choices(["peony", "willow", "ring", "finale"], [4, 3, 3, 1])[0])
        nextIdle = now + random.uniform(*idleGap)
    for item in [w for w in waiting if w[0] <= now]:
        waiting.remove(item)
        burst(item[1], item[2], item[3])

    move(dt)
    draw(canvas, dt)
    image = np.clip(canvas, 0, 255).astype(np.uint8)
    preview("fireworks", image)
    wled.image(image, brightness)

    #Wait for the next frame, but a press ends the wait at once
    nextFrame += pause
    wait = nextFrame - time.monotonic()
    if wait > 0:
        try:
            pressed.append(presses.get(timeout=wait))
            nextFrame = time.monotonic()
        except queue.Empty:
            pass
    else:
        nextFrame = time.monotonic()
