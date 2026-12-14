[![make.fun bounty](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/nguyenhuong74/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/rank.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/leaderboard)
[![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/nguyenhuong74/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/reward.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

# Loaf Achieved: A Flour-Dusted Robot's First Sourdough

A tiny, earnest teal kitchen robot — apron, face and little chef hat
thoroughly dusted white after losing a fight with a bag of flour — hoists its first
sourdough overhead on a wooden board. The loaf is hilariously lopsided,
leaning sideways with a sagging droop, pale score marks and flour settled
on its golden crown, as if it might slide off the board at any moment.
The robot's single glowing amber eye squints with pride, gazing up at its
creation, cheeks rosy, small smile triumphant. Around them: a warm,
uncluttered kitchen with a sunlit window, bunting, a shelf of jars, a
hanging pan, a tipped flour bag spilling onto the wooden counter, a
defeated mixing bowl, drifting flour puffs and sparkles.

## How it works

`main.py` is pure Python standard library — no Pillow, no numpy. The scene
is drawn procedurally with hand-written scanline rasterisers (ellipses,
polygons, capsules, rotated ellipses, translucent spans) onto a 2x
supersampled buffer, box-downsampled to 1024x1024 for smooth edges, and
encoded as a PNG by hand with `zlib` + `struct`. All flour specks and dust
motes use fixed random seeds, so every run produces the identical image.

## Run

```sh
python3 main.py
```

This creates `/output/` if needed and writes `/output/entry.png`.

## Validation

After writing, the program re-reads the file header and asserts:

- the PNG signature is present,
- the dimensions are exactly 1024x1024,
- the file size is at most 1 MiB.

It prints the output path, dimensions and byte size on success.
