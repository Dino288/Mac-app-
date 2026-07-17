import ast
import json
import math
import tkinter as tk
from dataclasses import asdict, dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


NODE_W = 190
NODE_H = 92
MAX_TRADE_ITEMS = 10
DEFAULT_ITEM_NAMES = ["Item 0", "Item 1", "Item 2", "Item 3"]
DEFAULT_CONVERSIONS = [32, 10, 0.3333333333333333]
DEFAULT_SELL_PRICES = [10, 1000, 0, 5000]


@dataclass
class Node:
    id: int
    label: str
    x: float
    y: float
    value: float | None = None
    formula: str = ""
    parent: int | None = None
    note: str = ""


class SafeMath:
    allowed_names = {
        "abs": abs,
        "round": round,
        "min": min,
        "max": max,
        "sqrt": math.sqrt,
        "pow": pow,
    }

    allowed_nodes = (
        ast.Expression,
        ast.BinOp,
        ast.UnaryOp,
        ast.Num,
        ast.Constant,
        ast.Name,
        ast.Load,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Pow,
        ast.Mod,
        ast.USub,
        ast.UAdd,
        ast.Call,
    )

    @classmethod
    def eval(cls, expression: str, x: float) -> float:
        tree = ast.parse(expression, mode="eval")
        for node in ast.walk(tree):
            if not isinstance(node, cls.allowed_nodes):
                raise ValueError("That formula uses something this app does not allow.")
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id not in cls.allowed_names:
                    raise ValueError("Only abs, round, min, max, sqrt, and pow can be called.")
            if isinstance(node, ast.Name) and node.id not in {"x", *cls.allowed_names.keys()}:
                raise ValueError(f"Unknown name: {node.id}")
        return float(eval(compile(tree, "<formula>", "eval"), {"__builtins__": {}}, {"x": x, **cls.allowed_names}))


class FlowMathApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("FlowMath")
        self.geometry("1120x840")
        self.minsize(860, 560)

        self.nodes: dict[int, Node] = {}
        self.next_id = 1
        self.selected_id: int | None = None
        self.drag_start: tuple[float, float] | None = None
        self.file_path: Path | None = None
        self.mc_vars: dict[str, tk.StringVar] = {}
        self.item_name_vars: dict[str, tk.StringVar] = {}
        self.item_count_var = tk.StringVar(value="4")
        self.goal_mode_var = tk.StringVar(value="Final item amount")
        self.mc_result = tk.StringVar(value="MC profit preview appears here.")
        self.selected_summary = tk.StringVar(value="Select a node to see details.")
        self.trade_chart_active = False

        self._build_ui()
        self._preview_minecraft_trade()
        self._new_chart()

    def _build_ui(self):
        self.configure(bg="#dcecff")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background="#dcecff")
        style.configure("TFrame", background="#dcecff")
        style.configure("TLabel", background="#dcecff", foreground="#10253f")
        style.configure("TButton", padding=(8, 5), background="#eaf3ff", foreground="#10253f")
        style.map("TButton", background=[("active", "#cfe5ff")])
        style.configure("Title.TLabel", font=("Helvetica", 15, "bold"))
        style.configure("Hint.TLabel", foreground="#45617f")
        style.configure("Primary.TButton", font=("Helvetica", 12, "bold"), background="#2f80ed", foreground="#ffffff")
        style.map("Primary.TButton", background=[("active", "#1f67c8")], foreground=[("active", "#ffffff")])

        toolbar = ttk.Frame(self, padding=(10, 8))
        toolbar.pack(fill=tk.X)

        actions = [
            ("New chart", self._new_chart),
            ("Open", self._open_chart),
            ("Save", self._save_chart),
            ("Add start", self._add_start),
            ("Add branch", self._add_branch),
            ("Edit selected", self._edit_selected),
            ("Delete", self._delete_selected),
            ("Recalculate", self._recalculate),
            ("Fit view", self._fit_view),
        ]
        for text, command in actions:
            ttk.Button(toolbar, text=text, command=command).pack(side=tk.LEFT, padx=3)

        help_text = "Tip: double-click a node to edit it. Formulas use x as the parent value."
        ttk.Label(toolbar, text=help_text, style="Hint.TLabel").pack(side=tk.LEFT, padx=14)

        self.status = tk.StringVar(value="Ready")
        ttk.Label(self, textvariable=self.status, padding=(10, 4)).pack(fill=tk.X, side=tk.BOTTOM)

        main = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main.pack(fill=tk.BOTH, expand=True)

        canvas_frame = ttk.Frame(main)
        main.add(canvas_frame, weight=4)

        self.canvas = tk.Canvas(canvas_frame, bg="#f3f8ff", highlightthickness=0, scrollregion=(0, 0, 1400, 1000))
        x_scroll = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=self.canvas.xview)
        y_scroll = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=x_scroll.set, yscrollcommand=y_scroll.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        canvas_frame.rowconfigure(0, weight=1)
        canvas_frame.columnconfigure(0, weight=1)

        side = ttk.Frame(main, padding=12)
        main.add(side, weight=1)
        self._build_side_panel(side)

        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<Double-Button-1>", self._on_canvas_double_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Delete>", lambda _: self._delete_selected())
        self.bind("<BackSpace>", lambda _: self._delete_selected())
        self.bind("<Command-s>", lambda _: self._save_chart())
        self.bind("<Command-o>", lambda _: self._open_chart())
        self.bind("<Control-s>", lambda _: self._save_chart())
        self.bind("<Control-o>", lambda _: self._open_chart())

    def _build_side_panel(self, parent: ttk.Frame):
        ttk.Label(parent, text="Selected node", style="Title.TLabel").pack(anchor="w")
        ttk.Label(parent, textvariable=self.selected_summary, wraplength=250, justify=tk.LEFT).pack(anchor="w", fill=tk.X, pady=(6, 10))
        ttk.Button(parent, text="Edit selected", command=self._edit_selected).pack(fill=tk.X)
        ttk.Button(parent, text="Add branch from selected", command=self._add_branch).pack(fill=tk.X, pady=(6, 14))

        ttk.Separator(parent).pack(fill=tk.X, pady=(0, 14))
        ttk.Label(parent, text="MC trade builder", style="Title.TLabel").pack(anchor="w", pady=(0, 8))

        count_row = ttk.Frame(parent)
        count_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(count_row, text="Number of items").pack(side=tk.LEFT)
        count = ttk.Spinbox(count_row, from_=2, to=MAX_TRADE_ITEMS, textvariable=self.item_count_var, width=5, command=self._refresh_trade_rows)
        count.pack(side=tk.RIGHT)
        self.item_count_var.trace_add("write", lambda *_: self._refresh_trade_rows())

        ttk.Label(parent, text="Goal mode").pack(anchor="w")
        goal_box = ttk.Combobox(
            parent,
            textvariable=self.goal_mode_var,
            values=("Final item amount", "Money to spend", "Profit to earn"),
            state="readonly",
        )
        goal_box.pack(fill=tk.X, pady=(2, 8))
        goal_box.bind("<<ComboboxSelected>>", lambda _event: self._preview_minecraft_trade(update_menu=False))

        ttk.Label(parent, text="Goal amount").pack(anchor="w")
        var = tk.StringVar(value="3")
        var.trace_add("write", lambda *_: self._preview_minecraft_trade(update_menu=False))
        self.mc_vars["target_amount"] = var
        ttk.Entry(parent, textvariable=var).pack(fill=tk.X, pady=(2, 8))

        ttk.Button(parent, text="Build / update trade chart", command=self._minecraft_trade, style="Primary.TButton").pack(fill=tk.X, pady=(4, 8))
        ttk.Button(parent, text="Preview profit ranking", command=self._show_profit_preview).pack(fill=tk.X)
        ttk.Label(parent, textvariable=self.mc_result, wraplength=230, justify=tk.LEFT).pack(anchor="w", fill=tk.X, pady=(10, 10))

        ttk.Separator(parent).pack(fill=tk.X, pady=(2, 10))
        ttk.Label(parent, text="Items and conversions", style="Hint.TLabel").pack(anchor="w")

        list_outer = ttk.Frame(parent)
        list_outer.pack(fill=tk.BOTH, expand=True)
        self.trade_canvas = tk.Canvas(list_outer, bg="#dcecff", highlightthickness=0, height=360)
        trade_scroll = ttk.Scrollbar(list_outer, orient=tk.VERTICAL, command=self.trade_canvas.yview)
        self.trade_canvas.configure(yscrollcommand=trade_scroll.set)
        self.trade_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        trade_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.trade_rows = ttk.Frame(self.trade_canvas)
        self.trade_canvas_window = self.trade_canvas.create_window((0, 0), window=self.trade_rows, anchor="nw")
        self.trade_rows.bind("<Configure>", self._update_trade_scroll)
        self.trade_canvas.bind("<Configure>", self._resize_trade_rows)
        self.trade_canvas.bind("<Enter>", lambda _event: self.trade_canvas.bind_all("<MouseWheel>", self._scroll_trade_rows))
        self.trade_canvas.bind("<Leave>", lambda _event: self.trade_canvas.unbind_all("<MouseWheel>"))
        self.item_rows: list[ttk.Frame] = []
        self.conversion_rows: list[ttk.Frame] = []

        for index in range(MAX_TRADE_ITEMS):
            row = ttk.Frame(self.trade_rows)
            self.item_rows.append(row)
            default_name = DEFAULT_ITEM_NAMES[index] if index < len(DEFAULT_ITEM_NAMES) else f"Item {index}"
            name_var = tk.StringVar(value=default_name)
            name_var.trace_add("write", lambda *_: self._preview_minecraft_trade(update_menu=False))
            self.item_name_vars[f"item{index}_name"] = name_var
            ttk.Label(row, text=f"Item {index} name").pack(anchor="w")
            ttk.Entry(row, textvariable=name_var).pack(fill=tk.X, pady=(2, 3))

            price_default = DEFAULT_SELL_PRICES[index] if index < len(DEFAULT_SELL_PRICES) else 0
            price_var = tk.StringVar(value=str(price_default))
            price_var.trace_add("write", lambda *_: self._preview_minecraft_trade(update_menu=False))
            self.mc_vars[f"item{index}_sell_price"] = price_var
            ttk.Label(row, text=("Buy price" if index == 0 else "Sell price")).pack(anchor="w")
            ttk.Entry(row, textvariable=price_var).pack(fill=tk.X, pady=(2, 7))

            if index < MAX_TRADE_ITEMS - 1:
                conv_row = ttk.Frame(self.trade_rows)
                self.conversion_rows.append(conv_row)
                default_conversion = DEFAULT_CONVERSIONS[index] if index < len(DEFAULT_CONVERSIONS) else 1
                conv_var = tk.StringVar(value=str(default_conversion))
                conv_var.trace_add("write", lambda *_: self._preview_minecraft_trade(update_menu=False))
                self.mc_vars[f"conversion{index}"] = conv_var
                ttk.Label(conv_row, text=f"Item {index} needed for 1 Item {index + 1}").pack(anchor="w")
                ttk.Entry(conv_row, textvariable=conv_var).pack(fill=tk.X, pady=(2, 7))

        self._refresh_trade_rows()

    def _update_trade_scroll(self, _event=None):
        self.trade_canvas.configure(scrollregion=self.trade_canvas.bbox("all"))

    def _resize_trade_rows(self, event):
        self.trade_canvas.itemconfigure(self.trade_canvas_window, width=event.width)

    def _scroll_trade_rows(self, event):
        self.trade_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _new_chart(self):
        self.nodes.clear()
        self.next_id = 1
        self.selected_id = None
        self.file_path = None
        self.trade_chart_active = False
        self._add_start()
        self._fit_view()
        self._draw()

    def _add_start(self):
        node = Node(self.next_id, "Starting Point", 560, 80, 0)
        self.nodes[node.id] = node
        self.next_id += 1
        self.selected_id = node.id
        self._draw()

    def _add_branch(self):
        if self.selected_id is None:
            messagebox.showinfo("Pick a node", "Select a node first, then add a branch.")
            return
        parent = self.nodes[self.selected_id]
        child_count = len([n for n in self.nodes.values() if n.parent == parent.id])
        node = Node(
            self.next_id,
            f"Branch {self.next_id}",
            parent.x + (child_count - 0.5) * 240,
            parent.y + 150,
            parent.value,
            "",
            parent.id,
        )
        self.nodes[node.id] = node
        self.next_id += 1
        self.selected_id = node.id
        self._draw()

    def _minecraft_trade(self):
        values = self._read_mc_values()
        if values is None:
            return
        plan = self._mc_plan(values)
        endings = plan["endings"]
        names = plan["names"]
        amounts = plan["amounts"]

        self.nodes.clear()
        self.next_id = 1
        self.file_path = None
        self.trade_chart_active = True

        center_x = 520
        start = self._make_node("Start comparison", center_x, 50, 0, "")
        previous = self._make_node(
            f"Buy {amounts[0]:g} {names[0]}",
            center_x,
            170,
            -plan["base_cost"],
            f"-({amounts[0]:g} * {values['sell_prices'][0]:g})",
            start.id,
        )
        chain_nodes = [previous]
        for index in range(1, plan["item_count"]):
            previous = self._make_node(
                f"Convert to {amounts[index]:g} {names[index]}",
                center_x,
                170 + index * 120,
                amounts[index],
                "",
                previous.id,
                note=f"{amounts[index - 1]:g} {names[index - 1]} becomes {amounts[index]:g} {names[index]}",
            )
            chain_nodes.append(previous)

        best = max(endings, key=lambda ending: ending["profit"])
        branch_nodes = []
        spacing = 240
        start_x = center_x - spacing * (len(endings) - 1) / 2
        branch_y = 210 + plan["item_count"] * 120
        for offset, ending in enumerate(endings):
            item_index = ending["item_index"]
            x = start_x + offset * spacing
            end_node = self._make_node(
                f"Ending: sell {names[item_index]}",
                x,
                branch_y,
                ending["profit"],
                f"({amounts[item_index]:g} * {values['sell_prices'][item_index]:g}) - {plan['base_cost']:g}",
                chain_nodes[item_index].id,
                note=f"Sale value {ending['sale_value']:g}",
            )
            if ending is best:
                end_node.note = f"BEST PROFIT. {end_node.note}"
            branch_nodes.append(end_node)

        self.selected_id = branch_nodes[endings.index(best)].id
        self.status.set(f"Comparison built. Best ending: {best['label']} with profit {best['profit']:g}.")
        self._set_mc_preview(values)
        self._fit_view()
        self._draw()

    def _active_item_count(self) -> int:
        try:
            count = int(float(self.item_count_var.get()))
        except ValueError:
            return 4
        return max(2, min(MAX_TRADE_ITEMS, count))

    def _refresh_trade_rows(self):
        count = self._active_item_count()
        for index, row in enumerate(self.item_rows):
            if index < count:
                row.pack(fill=tk.X, pady=3)
            else:
                row.pack_forget()
        for index, row in enumerate(self.conversion_rows):
            if index < count - 1:
                row.pack(fill=tk.X, pady=3)
            else:
                row.pack_forget()
        self._preview_minecraft_trade(update_menu=False)

    def _read_mc_values(self) -> dict[str, float] | None:
        count = self._active_item_count()
        parsed = {"item_count": count, "names": self._read_item_names(count), "sell_prices": [], "conversions": [], "goal_mode": self.goal_mode_var.get()}

        try:
            target_amount = float(self.mc_vars["target_amount"].get())
        except ValueError:
            messagebox.showwarning("Check number", "Target amount needs a number.")
            return None
        if target_amount <= 0:
            messagebox.showwarning("Check number", "Target amount must be above zero.")
            return None
        parsed["target_amount"] = target_amount

        for index in range(count):
            try:
                value = float(self.mc_vars[f"item{index}_sell_price"].get())
            except ValueError:
                messagebox.showwarning("Check number", f"{parsed['names'][index]} price needs a number.")
                return None
            if value < 0:
                messagebox.showwarning("Check number", f"{parsed['names'][index]} price cannot be below zero.")
                return None
            if index == 0 and value <= 0:
                messagebox.showwarning("Check number", f"{parsed['names'][index]} buy price must be above zero.")
                return None
            parsed["sell_prices"].append(value)

        for index in range(count - 1):
            try:
                value = float(self.mc_vars[f"conversion{index}"].get())
            except ValueError:
                messagebox.showwarning("Check number", f"Conversion from item {index} to item {index + 1} needs a number.")
                return None
            if value <= 0:
                messagebox.showwarning("Check number", "Conversion numbers must be above zero.")
                return None
            parsed["conversions"].append(value)
        return parsed

    def _read_item_names(self, count: int | None = None) -> list[str]:
        count = self._active_item_count() if count is None else count
        return [self.item_name_vars[f"item{index}_name"].get().strip() or f"Item {index}" for index in range(count)]

    def _preview_minecraft_trade(self, update_menu: bool = False):
        values = self._read_mc_values_quiet()
        if values is None:
            self.mc_result.set("Enter valid numbers to preview the trade.")
            return
        self._set_mc_preview(values)
        if update_menu:
            self._show_profit_preview(values)

    def _read_mc_values_quiet(self) -> dict | None:
        try:
            count = self._active_item_count()
            names = self._read_item_names(count)
            target_amount = float(self.mc_vars["target_amount"].get())
            sell_prices = [float(self.mc_vars[f"item{index}_sell_price"].get()) for index in range(count)]
            conversions = [float(self.mc_vars[f"conversion{index}"].get()) for index in range(count - 1)]
        except ValueError:
            return None
        if target_amount <= 0 or sell_prices[0] <= 0 or any(price < 0 for price in sell_prices) or any(value <= 0 for value in conversions):
            return None
        return {
            "item_count": count,
            "names": names,
            "target_amount": target_amount,
            "sell_prices": sell_prices,
            "conversions": conversions,
            "goal_mode": self.goal_mode_var.get(),
        }

    def _mc_plan(self, values: dict) -> dict:
        count = values["item_count"]
        names = values["names"]
        per_final = [0.0 for _ in range(count)]
        per_final[-1] = 1.0
        for index in range(count - 2, -1, -1):
            per_final[index] = per_final[index + 1] * values["conversions"][index]
        base_cost_per_final = per_final[0] * values["sell_prices"][0]

        target_amount = values["target_amount"]
        goal_mode = values.get("goal_mode", "Final item amount")
        if goal_mode == "Money to spend":
            target_amount = target_amount / base_cost_per_final if base_cost_per_final > 0 else 0
        elif goal_mode == "Profit to earn":
            best_profit_per_final = max(
                per_final[index] * values["sell_prices"][index] - base_cost_per_final for index in range(1, count)
            )
            target_amount = target_amount / best_profit_per_final if best_profit_per_final > 0 else 0

        amounts = [0.0 for _ in range(count)]
        amounts[-1] = target_amount
        for index in range(count - 2, -1, -1):
            amounts[index] = amounts[index + 1] * values["conversions"][index]
        base_cost = amounts[0] * values["sell_prices"][0]
        endings = []
        for index in range(1, count):
            sale_value = amounts[index] * values["sell_prices"][index]
            endings.append(
                {
                    "key": f"item{index}",
                    "item_index": index,
                    "label": f"Sell {names[index]}",
                    "sale_value": sale_value,
                    "profit": sale_value - base_cost,
                }
            )
        return {
            "item_count": count,
            "amounts": amounts,
            "base_cost": base_cost,
            "endings": endings,
            "names": names,
            "goal_mode": goal_mode,
            "requested_goal": values["target_amount"],
        }

    def _set_mc_preview(self, values: dict[str, float]):
        plan = self._mc_plan(values)
        best = max(plan["endings"], key=lambda ending: ending["profit"])
        names = plan["names"]
        lines = [
            f"Goal: {plan['goal_mode']} = {plan['requested_goal']:g}",
            f"Final amount: {plan['amounts'][-1]:g} {names[-1]}",
            f"{names[0]} needed: {plan['amounts'][0]:g}",
            f"Base cost: {plan['base_cost']:g}",
            "",
            "Endings:",
        ]
        for ending in plan["endings"]:
            marker = "best" if ending is best else ""
            suffix = f" ({marker})" if marker else ""
            lines.append(f"{ending['label']}: {ending['profit']:g}{suffix}")
        self.mc_result.set("\n".join(lines))

    def _show_profit_preview(self, values: dict[str, float] | None = None):
        if values is None:
            values = self._read_mc_values()
            if values is None:
                return
        plan = self._mc_plan(values)
        ranked = sorted(plan["endings"], key=lambda ending: ending["profit"], reverse=True)

        dialog = tk.Toplevel(self)
        dialog.title("Profit Ranking")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text="Most to least profitable", style="Title.TLabel").pack(anchor="w", pady=(0, 10))

        for index, ending in enumerate(ranked, start=1):
            text = f"{index}. {ending['label']}    Profit: {ending['profit']:g}    Sale: {ending['sale_value']:g}"
            ttk.Label(frame, text=text).pack(anchor="w", pady=3)

        ttk.Button(frame, text="Close", command=dialog.destroy).pack(anchor="e", pady=(14, 0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def _make_node(self, label: str, x: float, y: float, value: float | None = None, formula: str = "", parent: int | None = None, note: str = "") -> Node:
        node = Node(self.next_id, label, x, y, value, formula, parent, note)
        self.nodes[node.id] = node
        self.next_id += 1
        return node

    def _edit_selected(self):
        if self.selected_id is None:
            messagebox.showinfo("No node selected", "Click a node first, then edit it.")
            return
        node = self.nodes[self.selected_id]
        dialog = NodeDialog(self, node)
        self.wait_window(dialog)
        if dialog.result:
            node.label, value_text, node.formula, node.note = dialog.result
            node.value = self._parse_value(value_text)
            self._recalculate()
            self._update_selected_summary()

    def _delete_selected(self):
        if self.selected_id is None:
            return
        to_delete = self._descendants(self.selected_id) | {self.selected_id}
        for node_id in to_delete:
            self.nodes.pop(node_id, None)
        self.selected_id = None
        self._draw()
        self._update_selected_summary()

    def _descendants(self, node_id: int) -> set[int]:
        children = {n.id for n in self.nodes.values() if n.parent == node_id}
        return children | {d for child in children for d in self._descendants(child)}

    def _parse_value(self, text: str) -> float | None:
        text = text.strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            messagebox.showwarning("Value ignored", "Value must be a number.")
            return None

    def _recalculate(self):
        if self.trade_chart_active:
            self._minecraft_trade()
            self.status.set("Trade chart recalculated from the builder settings.")
            return
        for node in sorted(self.nodes.values(), key=lambda n: n.y):
            if node.parent is None or not node.formula.strip():
                continue
            parent = self.nodes.get(node.parent)
            if parent and parent.value is not None:
                try:
                    node.value = SafeMath.eval(node.formula, parent.value)
                except Exception as exc:
                    self.status.set(f"Could not calculate {node.label}: {exc}")
                    self._draw()
                    return
        self.status.set("Calculated flow values")
        self._draw()

    def _draw(self):
        self.canvas.delete("all")
        self._update_canvas_region()
        for node in self.nodes.values():
            if node.parent in self.nodes:
                parent = self.nodes[node.parent]
                self._draw_connector(parent, node)
        for node in self.nodes.values():
            self._draw_node(node)
        self._update_selected_summary()

    def _update_canvas_region(self):
        if not self.nodes:
            self.canvas.configure(scrollregion=(0, 0, 1400, 1000))
            return
        max_x = max(node.x + NODE_W for node in self.nodes.values()) + 180
        max_y = max(node.y + NODE_H for node in self.nodes.values()) + 180
        self.canvas.configure(scrollregion=(0, 0, max(1400, max_x), max(1000, max_y)))

    def _fit_view(self):
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def _update_selected_summary(self):
        if self.selected_id not in self.nodes:
            self.selected_summary.set("Select a node to see details.")
            return
        node = self.nodes[self.selected_id]
        value = "empty" if node.value is None else f"{node.value:g}"
        formula = node.formula if node.formula else "none"
        note = f"\nNote: {node.note}" if node.note else ""
        children = len([n for n in self.nodes.values() if n.parent == node.id])
        self.selected_summary.set(
            f"{node.label}\n"
            f"Value: {value}\n"
            f"Formula: {formula}\n"
            f"Branches: {children}"
            f"{note}"
        )

    def _draw_connector(self, parent: Node, child: Node):
        x1, y1 = parent.x + NODE_W / 2, parent.y + NODE_H
        x2, y2 = child.x + NODE_W / 2, child.y
        mid_y = (y1 + y2) / 2
        self.canvas.create_line(x1, y1, x1, mid_y, x2, mid_y, x2, y2, smooth=True, width=3, fill="#5c6f68", arrow=tk.LAST)

    def _draw_node(self, node: Node):
        selected = node.id == self.selected_id
        fill = "#fffdf7" if not selected else "#e6f3ff"
        outline = "#27332f" if selected else "#a9afa7"
        self.canvas.create_rectangle(node.x + 4, node.y + 5, node.x + NODE_W + 4, node.y + NODE_H + 5, fill="#d7ddd7", outline="", tags=(f"node:{node.id}", "node"))
        self.canvas.create_rectangle(node.x, node.y, node.x + NODE_W, node.y + NODE_H, fill=fill, outline=outline, width=3 if selected else 2, tags=(f"node:{node.id}", "node"))
        self.canvas.create_text(node.x + 12, node.y + 14, anchor="nw", text=node.label, fill="#1f2825", font=("Helvetica", 14, "bold"), width=NODE_W - 24, tags=(f"node:{node.id}", "node"))
        value = "" if node.value is None else f"Value: {node.value:g}"
        formula = f"Formula: {node.formula}" if node.formula else (node.note if node.note else "No formula")
        self.canvas.create_text(node.x + 12, node.y + 47, anchor="nw", text=value, fill="#38504a", font=("Helvetica", 12), tags=(f"node:{node.id}", "node"))
        self.canvas.create_text(node.x + 12, node.y + 66, anchor="nw", text=formula, fill="#72664f", font=("Helvetica", 10), width=NODE_W - 24, tags=(f"node:{node.id}", "node"))

    def _on_canvas_click(self, event):
        canvas_x = self.canvas.canvasx(event.x)
        canvas_y = self.canvas.canvasy(event.y)
        item = self.canvas.find_withtag(tk.CURRENT)
        self.selected_id = None
        if item:
            tags = self.canvas.gettags(item[0])
            for tag in tags:
                if tag.startswith("node:"):
                    self.selected_id = int(tag.split(":")[1])
                    self.drag_start = (canvas_x, canvas_y)
                    break
        self._draw()

    def _on_canvas_double_click(self, _event):
        if self.selected_id is not None:
            self._edit_selected()

    def _on_drag(self, event):
        if self.selected_id is None or self.drag_start is None:
            return
        canvas_x = self.canvas.canvasx(event.x)
        canvas_y = self.canvas.canvasy(event.y)
        last_x, last_y = self.drag_start
        node = self.nodes[self.selected_id]
        node.x += canvas_x - last_x
        node.y += canvas_y - last_y
        self.drag_start = (canvas_x, canvas_y)
        self._draw()

    def _on_release(self, _event):
        self.drag_start = None

    def _save_chart(self):
        if self.file_path is None:
            filename = filedialog.asksaveasfilename(defaultextension=".flowmath", filetypes=[("FlowMath", "*.flowmath"), ("JSON", "*.json")])
            if not filename:
                return
            self.file_path = Path(filename)
        data = {"next_id": self.next_id, "nodes": [asdict(node) for node in self.nodes.values()]}
        self.file_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        self.status.set(f"Saved {self.file_path.name}")

    def _open_chart(self):
        filename = filedialog.askopenfilename(filetypes=[("FlowMath", "*.flowmath"), ("JSON", "*.json")])
        if not filename:
            return
        data = json.loads(Path(filename).read_text(encoding="utf-8"))
        self.nodes = {}
        for item in data.get("nodes", []):
            item.setdefault("note", "")
            self.nodes[item["id"]] = Node(**item)
        self.next_id = data.get("next_id", max(self.nodes.keys(), default=0) + 1)
        self.file_path = Path(filename)
        self.selected_id = None
        self.trade_chart_active = False
        self._draw()
        self.status.set(f"Opened {self.file_path.name}")


class NodeDialog(tk.Toplevel):
    def __init__(self, parent: FlowMathApp, node: Node):
        super().__init__(parent)
        self.title("Edit Node")
        self.resizable(False, False)
        self.result = None
        self.transient(parent)
        self.grab_set()

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Name").grid(row=0, column=0, sticky="w")
        self.label_var = tk.StringVar(value=node.label)
        ttk.Entry(frame, textvariable=self.label_var, width=34).grid(row=1, column=0, sticky="ew", pady=(0, 10))

        ttk.Label(frame, text="Value").grid(row=2, column=0, sticky="w")
        self.value_var = tk.StringVar(value="" if node.value is None else f"{node.value:g}")
        ttk.Entry(frame, textvariable=self.value_var, width=34).grid(row=3, column=0, sticky="ew", pady=(0, 10))

        ttk.Label(frame, text="Formula, using x as the parent value").grid(row=4, column=0, sticky="w")
        self.formula_var = tk.StringVar(value=node.formula)
        ttk.Entry(frame, textvariable=self.formula_var, width=34).grid(row=5, column=0, sticky="ew", pady=(0, 10))

        ttk.Label(frame, text="Note").grid(row=6, column=0, sticky="w")
        self.note_var = tk.StringVar(value=node.note)
        ttk.Entry(frame, textvariable=self.note_var, width=34).grid(row=7, column=0, sticky="ew", pady=(0, 14))

        buttons = ttk.Frame(frame)
        buttons.grid(row=8, column=0, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side=tk.LEFT, padx=4)
        ttk.Button(buttons, text="Save", command=self._save).pack(side=tk.LEFT)

        self.bind("<Return>", lambda _: self._save())
        self.bind("<Escape>", lambda _: self.destroy())

    def _save(self):
        self.result = (self.label_var.get().strip() or "Untitled", self.value_var.get(), self.formula_var.get().strip(), self.note_var.get().strip())
        self.destroy()


if __name__ == "__main__":
    FlowMathApp().mainloop()
