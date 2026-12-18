# Jack's Block Shop

**JackCraft** — paint the six sides of a Minecraft block, watch it turn in 3‑D,
then send it into the game.

A desktop app for kids who already know Minecraft and want to make their own
blocks. The painting grid is exactly 16×16, the same size as a real Minecraft
texture, so what you draw *is* what the game shows — no blurring, no surprises.

![Jack's Block Shop](docs/screenshot.png)

## What it does

- **A 16×16 pixel painter** with pencil, eraser, flood fill, colour picker,
  line, box and solid box, plus left/right and top/bottom mirroring.
- **Link the sides together.** Click a side to paint it; right‑click to link
  it. Anything you paint lands on every linked side at once — which is how a
  grass‑style block works (four sides the same, top and bottom their own).
- **A live 3‑D block.** Drag to turn it, scroll to zoom, or let it spin.
  Every one of the 16×16 pixels is drawn as a real square, shaded the way
  Minecraft shades a block's top, sides and bottom — at full resolution
  while it moves, not just when it is sitting still.
- **All six sides laid out** along the bottom, updating as you draw.
- **Save and load** as a readable `.json` file.
- **Start from a real Minecraft texture** — the app reads the block textures
  straight out of the Minecraft version you have installed, so you can open
  oak planks, paint over them, and send them back.
- **Put it in Minecraft** as a resource pack, written straight into
  `~/.minecraft/resourcepacks`. No mods needed.
- **Nintendo Switch Pro Controller support**, read directly from
  `/dev/input/js0`.
- **Background music the app makes up itself**, under *Sound → Background
  music*, with four levels under *Sound → How loud*. Nothing is shipped and
  nothing is licensed: it synthesises a quiet ambient piece with `math` and
  `wave`, a new one every time, so there is no short loop to get sick of.

## Running it

```bash
python3 jacksblockshop.py
```

That is all. There is nothing to install: the whole program uses only Python's
own standard library — no Pillow, no pygame, no numpy. It needs Python 3.8 or
newer and `tkinter`, which Linux Mint already has. If it is ever missing:

```bash
sudo apt install python3-tk
```

Open a saved block directly with `python3 jacksblockshop.py blocks/grass.json`,
or start without looking for a gamepad using `--no-controller`.

## Making a grass block

1. Press **Four sides**, then paint dirt with a strip of grass along the top.
   All four sides fill in together.
2. Click **Top** on its own and paint the grass.
3. Click **Bottom** on its own and paint the dirt.
4. Press **Put it in Minecraft…**, choose a block for it to take over, and
   turn the pack on in *Options → Resource Packs*.

## The controller

Plug a Pro Controller in over USB, or pair it over Bluetooth, and the app
finds it by itself — Linux's `hid-nintendo` driver does all the work.

| Control | What it does |
| --- | --- |
| Left stick / D‑pad | move around the grid |
| **A** | paint (hold it and move to draw) |
| **B** | rub out |
| **Y** / **X** | fill / pick up a colour |
| **L** / **R** | previous / next colour |
| **ZL** / **ZR** | move to another side of the block |
| Left stick click | step through the link presets |
| Right stick | turn the 3‑D block |
| **−** / **+** | undo / save |

Linux kernels number gamepad buttons differently, so if a button does the
wrong thing, open **Controller → Set up the controller…**, press **Learn**
next to the job you want, and press the button. Settings are kept in
`~/.config/jacksblockshop/controller.json`.

If the app says it found a controller but is not allowed to read it:

```bash
sudo usermod -aG input $USER     # then log out and back in
```

## How the Minecraft export works

Java Edition lets a resource pack replace the look of a block it already has,
with no mod involved. The exporter writes a `.zip` containing:

```
pack.mcmeta                                         which versions it suits
pack.png                                            the icon in the pack menu
assets/minecraft/textures/block/jackcraft_<name>_up.png     …and the other five
assets/minecraft/models/block/<target>.json         a cube using those six
jackcraft_block.json                                your block, so a pack can be reopened
```

The model is a plain `minecraft:block/cube` pointing at the six textures, which
is why every side can be different. Blocks the game tints green — grass, leaves —
are deliberately missing from the target list, because the tint would wreck your
colours. See‑through squares use the same `force_translucent` trick vanilla
glass uses, so holes work on any block, not just glass.

**This does not add a *new* block to the game.** It redresses one that is
already there. A genuinely new block, with its own name and behaviour, needs a
Fabric mod — that is the next chapter (see below). The **Block details…**
screen already stores a show‑off name, a glow level and notes, waiting for it.

## What's in the box

```
jacksblockshop.py        start here
blockshop/
  model.py               the block: six faces, undo history, shape maths
  pngio.py               reading and writing PNGs with only zlib and struct
  cube.py                turning a block plus a camera angle into flat shapes
  painter.py             the big painting grid
  facestrip.py           the six little sides along the bottom
  palette.py             colours
  cubeview.py            the spinning 3‑D block
  controller.py          reading /dev/input/js0
  music.py               making up the background music
  mcexport.py            building the resource pack
  mcassets.py            borrowing textures from the installed Minecraft
  app.py                 the window, the menus and the dialogs
  theme.py               shared colours and fonts
tests/test_core.py       53 tests for everything that is not a widget
blocks/                  where saved blocks go
```

Run the tests with:

```bash
python3 -m unittest discover -s tests
```

## How the 3‑D block keeps up

Drawing 256 little squares per visible face is what used to make turning the
block slow, and the first version dealt with that by drawing every third
pixel while it was being dragged — which is why it went blocky in your hand.
Instead, runs of the same colour are now merged into single rectangles before
anything is drawn. A solid face is one shape rather than 256, a normal painted
one is around fifty, and the picture is identical either way, because the
squares have no outline. Full detail, all the time, and nothing to switch.

## Next chapter

- A Fabric mod so a painted block really is a new block, with its own name,
  hardness, glow and sound. (Fabric is already installed on this machine.)
- Several blocks in one pack instead of one at a time.
- Copy a side to the clipboard, rotate and flip a side.
- Stairs, slabs and other shapes, not only full cubes.

---

Made by Jack and Dad, with Claude.

## License

MIT. See [LICENSE](LICENSE).

Not affiliated with, endorsed by or associated with Mojang or Microsoft. Minecraft is their trademark. This app reads the textures from the copy of Minecraft you already have installed; it ships none of them.
