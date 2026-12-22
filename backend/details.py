"""
The optional parts of an entry: how sure the sender is, what was assumed, what comes next, data series, equations and a CFD setup.
Nothing here is required. What is given is checked and kept as it was sent; every number that can be worked out from it
(a line of best fit, an equation's result, how much changed between meshes) is worked out here, never by a language model.
"""
import ast
import math
import operator
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

MAX_POINTS = 2000


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Series(_Part):
    name: str = Field(..., min_length=1, max_length=80, description="What the line shows, e.g. 'Cl, 2.1M cells'")
    x: List[float] = Field(..., min_length=1, max_length=MAX_POINTS)
    y: List[float] = Field(..., min_length=1, max_length=MAX_POINTS)
    x_label: str = Field("", max_length=60)
    y_label: str = Field("", max_length=60)
    x_unit: str = Field("", max_length=24)
    y_unit: str = Field("", max_length=24)
    kind: Literal["measured", "computed", "projected"] = Field("measured", description="'projected' is drawn apart, as a future design or an estimate")

    @model_validator(mode="after")
    def _as_long(self):
        if len(self.x) != len(self.y):
            raise ValueError("x and y must have the same number of values")
        return self


class Equation(_Part):
    formula: str = Field(..., min_length=1, max_length=300, description="Plain text, e.g. 'L = 0.5 * rho * V^2 * S * Cl'")
    inputs: Dict[str, float] = Field(default_factory=dict, max_length=30, description="Each symbol's value, in the units given")
    units: Dict[str, str] = Field(default_factory=dict, max_length=30, description="Each symbol's unit")
    result: Optional[float] = Field(None, description="The value you got")
    unit: str = Field("", max_length=24, description="The result's unit")


class Mesh(_Part):
    name: str = Field("", max_length=40)
    cells: int = Field(..., gt=0)
    value: float = Field(..., description="The quantity you compare between meshes, e.g. Cl")


class Cfd(_Part):
    solver: str = Field("", max_length=120)
    setup: str = Field("", max_length=1500, description="Turbulence model, boundary conditions, reference values")
    quantity: str = Field("", max_length=60, description="What is compared between meshes, by hand and with a test, e.g. 'Cl'")
    unit: str = Field("", max_length=24)
    meshes: List[Mesh] = Field(default_factory=list, max_length=12)
    residuals: Dict[str, float] = Field(default_factory=dict, max_length=20, description="Final residual of each equation")
    y_plus: Optional[float] = Field(None, ge=0, description="Highest y+ on the walls")
    mass_in: Optional[float] = None
    mass_out: Optional[float] = None
    hand_calculation: Optional[float] = Field(None, description="The same quantity worked out by hand")
    test_value: Optional[float] = Field(None, description="The same quantity from a real test. Leave it out if there was none")
    test_source: str = Field("", max_length=300)


class Details(_Part):
    confidence: Optional[Literal["high", "medium", "low"]] = Field(None, description="How sure you are of the result")
    assumptions: List[str] = Field(default_factory=list, max_length=20, description="What the result rests on, one short sentence each")
    next_steps: List[str] = Field(default_factory=list, max_length=10, description="What the reader should do next, one short sentence each")
    series: List[Series] = Field(default_factory=list, max_length=12, description="Data to plot. Only series with the same units share a chart")
    equations: List[Equation] = Field(default_factory=list, max_length=12)
    cfd: Optional[Cfd] = None

    @model_validator(mode="after")
    def _short_lines(self):
        for line in [*self.assumptions, *self.next_steps]:
            if not line.strip() or len(line) > 400:
                raise ValueError("each assumption and next step must have 1 to 400 characters")
        return self


FIELDS = tuple(Details.model_fields)


def clean(given: Dict[str, Any]) -> Dict[str, Any]:
    """The optional parts found in a request, checked. Raises ValueError with a sentence the sender can act on."""
    raw = {k: given[k] for k in FIELDS if given.get(k) not in (None, "", [], {})}
    try:
        return Details.model_validate(raw).model_dump(exclude_none=True, exclude_defaults=True)
    except ValidationError as exc:
        first = exc.errors()[0]
        raise ValueError(f"'{'.'.join(str(p) for p in first['loc']) or 'entry'}': {first['msg'].removeprefix('Value error, ')}") from None


def schema() -> Dict[str, Any]:
    """The JSON schema of each optional field, for the tools that agents use to send entries."""
    whole = Details.model_json_schema()
    parts = whole.get("$defs", {})

    def flat(node: Any) -> Any:
        if isinstance(node, list):
            return [flat(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return flat(parts[node["$ref"].rsplit("/", 1)[1]])
        options = node.get("anyOf")
        if options:  # "this or nothing": these fields are optional already
            kept = [o for o in options if o.get("type") != "null"]
            if len(kept) == 1:
                return {**flat(kept[0]), **{k: v for k, v in node.items() if k in ("description",)}}
        return {k: ({n: flat(p) for n, p in v.items()} if k == "properties" else flat(v)) for k, v in node.items() if k not in ("title", "default")}

    return {name: flat(whole["properties"][name]) for name in FIELDS}


# --- What code works out ---

def line_of_best_fit(x: List[float], y: List[float]) -> Optional[Dict[str, float]]:
    """Least squares through three or more points: y = slope * x + start, and how much of the spread it explains."""
    n = len(x)
    if n < 3:
        return None
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    slope = sxy / sxx
    return {"slope": slope, "start": my - slope * mx, "r2": sxy * sxy / (sxx * syy)}


_DO = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg, ast.UAdd: operator.pos}
_CALL = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan, "exp": math.exp, "ln": math.log, "log": math.log, "log10": math.log10, "abs": abs, "radians": math.radians, "degrees": math.degrees}


def evaluate(formula: str, inputs: Dict[str, float]) -> Optional[float]:
    """The right-hand side of a plain formula with its inputs filled in. None when it is not plain arithmetic: then nothing is claimed."""
    right = formula.split("=", 1)[-1]
    for a, b in (("^", "**"), ("·", "*"), ("×", "*"), ("÷", "/"), ("−", "-"), ("²", "**2"), ("³", "**3"), ("π", "pi"), ("√", "sqrt")):
        right = right.replace(a, b)
    names = {"pi": math.pi, **inputs}

    def work(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.Name):
            return float(names[node.id])
        if isinstance(node, ast.UnaryOp) and type(node.op) in _DO:
            return _DO[type(node.op)](work(node.operand))
        if isinstance(node, ast.BinOp):
            left, r = work(node.left), work(node.right)
            if isinstance(node.op, ast.Pow):
                value = math.pow(left, r)  # floats only, so it overflows at once instead of growing
            else:
                value = _DO[type(node.op)](left, r)
            return value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1 and not node.keywords:
            return float(_CALL[node.func.id](work(node.args[0])))
        raise ValueError("not plain arithmetic")

    try:
        value = work(ast.parse(right.strip(), mode="eval").body)
        return value if math.isfinite(value) else None
    except (SyntaxError, ValueError, KeyError, ArithmeticError, TypeError, RecursionError, MemoryError):
        return None


def _apart(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """How far a is from b, in percent of b."""
    return None if a is None or not b else (a - b) / abs(b) * 100


def worked_out(details: Dict[str, Any]) -> Dict[str, Any]:
    """Everything the boards show that nobody typed in."""
    out: Dict[str, Any] = {}
    if details.get("series"):
        out["fits"] = [line_of_best_fit(s["x"], s["y"]) for s in details["series"]]
    if details.get("equations"):
        out["equations"] = []
        for eq in details["equations"]:
            value = evaluate(eq["formula"], eq.get("inputs", {}))
            stated = eq.get("result")
            agrees = None if value is None or stated is None else math.isclose(value, stated, rel_tol=0.01, abs_tol=1e-9)
            out["equations"].append({"value": value, "agrees": agrees})
    cfd = details.get("cfd")
    if cfd:
        meshes = sorted(cfd.get("meshes", []), key=lambda m: m["cells"])
        finest = meshes[-1]["value"] if meshes else None
        into, back = cfd.get("mass_in"), cfd.get("mass_out")
        out["cfd"] = {
            "finest": finest,
            "mesh_change_percent": _apart(finest, meshes[-2]["value"]) if len(meshes) > 1 else None,
            "mass_imbalance_percent": abs(abs(into) - abs(back)) / abs(into) * 100 if into and back is not None else None,
            "from_hand_percent": _apart(finest, cfd.get("hand_calculation")),
            "from_test_percent": _apart(finest, cfd.get("test_value")),
            "validated": cfd.get("test_value") is not None,  # without a real test it stays "unvalidated", however good the rest looks
        }
    return out
