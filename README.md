# FlowMath

A small desktop app for building branching flow charts with optional math.

## Run

### Mac

Double-click `FlowMath Launcher.app`, double-click `run.command`, or run:

```sh
python3 flow_math_app.py
```

### Windows

Double-click `run-windows.bat`, or run:

```bat
py -3 flow_math_app.py
```

## Use

- `Start` adds a new starting point.
- Select a box, then `Branch` to add a child branch.
- Drag boxes around the canvas.
- `Edit` changes the node name, value, or formula.
- The right-side trade builder lets you use 2 to 10 custom items. Change `Number of items` to add or remove item rows, name each item, set conversion rates, then compare selling each item.
- `Goal mode` can calculate from a final item amount, from money you can spend, or from profit you want to earn.
- Trade ending branches attach to the item they sell, so one item can branch into multiple possible outcomes.
- `Preview profit` opens a ranked list from most profitable to least profitable.
- Formulas use `x` as the parent value. Examples: `x * 2`, `x + 10`, `sqrt(x)`.
- `Recalculate` rebuilds the trade chart from the builder settings, or updates formula-based values on manual charts.
- `Save` and `Open` use `.flowmath` files.
