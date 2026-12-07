# FrameCadence

FrameCadence is a desktop bench for checking mixed-rate film conforms. Edit the cut list, follow individual film frames and repeated fields into the program, and hand off a reference raster with its source addresses. The two enclosed projects depict original geometric footage created in memory. No media download or encoder is required.

## Start

Requires Python 3.10 or later with Tk 8.6. On Debian or Ubuntu install `python3-tk` for the system Python. Run from this directory.

```sh
python3 -B -m framecadence
python3 -B -m framecadence examples/gate-check.json
```

The default project, **Station light study**, combines 24000/1001 fps film, a progressive 25 fps reel, and a bottom-first 24 fps reel, on a 30000/1001 fps program. **Gate edge check** exercises an odd capture-field tail and a 50 fps source.

## Work a cut

1. Enter program frame **2** and choose **Go**. The program image uses alternating rows from reel A film frames 1 and 2. The adjacent source panel shows an unmixed film frame. **Next** and **Previous** change only that source panel.
2. Choose **Next cut**. The first frame of *crossing* is 20. Click *canopy* in the cut list, enter **2** beside **Roll following cut by**, and choose **Roll**. The cut moves to 22. From 22 onward the right shot retains its original source addresses. A roll that exhausts a source or empties a shot leaves the current project intact.
3. With *crossing* active, edit **Speed ×** or the native source-in and choose **Apply shot**. The editor accepts fractions like `3/2`. To append a shot, choose **New shot** and give it a distinct ID.
4. While checking frames frame by frame, seek to a frame inside a shot and choose **Split shot at program frame**. The shot divides at the selected frame: the right half starts on that frame and becomes an independent shot you can edit on its own, while both halves keep the exact source addresses and two-field scan rows the frames already had, so no picture jumps. The button is unavailable on a shot's first frame; splitting there, or outside a shot, leaves the working edit and the current position unchanged. New shots take an `<id>-split` name and a numbered suffix if that name exists.
5. On **Reel cadence**, select a reel and edit its repeating field counts or its first field. Setting a blank cycle makes it progressive. Native source-ins remain numeric addresses in the newly interpreted reel and the change is validated across all the reel's shots. Film, field and program addresses are all zero-based.
6. **Save project** writes a JSON workfile. **Export frame** writes a ZIP with `reference.ppm` and `reference.json`. The record includes exact clocks, the shot, the reel, a digest of the editable project, scan rows by field parity and the image digest. **Inspect reference** checks the recorded image digest and shows the raster. Open a saved project to reconstruct the cut list and edit again.

A program slot samples from the left edge of its time interval. Each shot advances by the reel's native clock rate × speed / program fps. A progressive reel has one native tick per film frame. A repeated-field reel has one native tick per capture field and a transport rate based on the mean field count in its cycle. The integer part of the address selects the first field and the following tick provides the opposite scan lines. At the end of a reel, an unmatched field is completed from the same film frame and marked as tail fill. Output implied by this model is a conform reference image, not a decoded or broadcast-ready video stream.

## Checks

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
xvfb-run -a -s '-screen 0 1280x900x24' python3 -B -m unittest discover -s tests -p desktop_flow.py -v
```

The first check needs no display. The second opens Tk and drives the editing, seeking and export controls. On a graphical desktop run its Python command directly.

## Colour proof desk

Open **Colour proof…** from a programme frame. The desk uses the conform as it was when opened. Changing the look or scope limits leaves the main editing session alone.

- Use **Picture and levels** to compare the actual assembled raster against the adjusted picture. Inspect channel histograms, the luma waveform, limit excursions, or a pixel probe. Save the channel levels and inspection limits in a setup file.
- **Range checks** measures the selected programme frames. Open a row to see its picture with the recorded look. The shot summary compares original and adjusted exposure counts; a sampled frame in the plot can be reopened. Save a measurements CSV, portable ZIP, or standalone HTML proof.
- **Probe route** measures named pixel neighbourhoods across the same frame selection. **Proof notes** records review findings separately from the editable conform.

Use **Open portable proof…** to reopen a proof ZIP and reproduce its look from the packaged raster. Share the HTML proof to inspect the same sample frames in a browser. Run the optional desktop checks by selecting the `*_flow.py` pattern.
