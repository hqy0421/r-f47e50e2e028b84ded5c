from dataclasses import dataclass

RGB = ("red", "green", "blue")
LOOK_SCHEMA = "framecadence.proof-look/1"


def require_integer(value, lower, upper, field):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f"{field} must be a whole number from {lower} through {upper}.")
    return value


@dataclass(frozen=True)
class Levels:
    floor: int = 0
    ceiling: int = 255
    gamma: int = 100
    trim: int = 0

    def checked(self, name):
        require_integer(self.floor, 0, 254, f"{name} black point")
        require_integer(self.ceiling, self.floor + 1, 255, f"{name} white point")
        require_integer(self.gamma, 25, 400, f"{name} midtone exponent")
        require_integer(self.trim, -48, 48, f"{name} output trim")
        return self

    def encode(self):
        return {"floor": self.floor, "ceiling": self.ceiling, "gamma": self.gamma, "trim": self.trim}

    @classmethod
    def decode(cls, row, name):
        if type(row) is not dict or set(row) != {"floor", "ceiling", "gamma", "trim"}:
            raise ValueError(f"{name} needs black point, white point, gamma, and trim.")
        try:
            return cls(**row).checked(name)
        except TypeError as error:
            raise ValueError(f"{name} levels are malformed.") from error


@dataclass(frozen=True)
class Look:
    label: str = "Neutral proof"
    red: Levels = Levels()
    green: Levels = Levels()
    blue: Levels = Levels()
    saturation: int = 100

    def checked(self):
        if type(self.label) is not str or not 1 <= len(self.label.strip()) <= 64:
            raise ValueError("Give the look a name with 1 to 64 characters.")
        if any(ord(ch) < 32 for ch in self.label):
            raise ValueError("The look name contains a control character.")
        for key in RGB:
            getattr(self, key).checked(key.capitalize())
        require_integer(self.saturation, 0, 200, "Saturation")
        return self

    def encode(self):
        self.checked()
        return {
            "schema": LOOK_SCHEMA, "name": self.label, "saturation": self.saturation,
            "channels": {key: getattr(self, key).encode() for key in RGB},
        }

    @classmethod
    def decode(cls, data):
        if type(data) is not dict or data.get("schema") != LOOK_SCHEMA:
            raise ValueError("The selected file is not a FrameCadence proof look.")
        channels = data.get("channels")
        if type(channels) is not dict or set(channels) != set(RGB):
            raise ValueError("A proof look needs red, green, and blue levels.")
        values = {name: Levels.decode(channels[name], name.capitalize()) for name in RGB}
        return cls(label=data.get("name"), saturation=data.get("saturation"), **values).checked()


def default_looks():
    return (
        Look(),
        Look(
            "Warm stock preview",
            Levels(12, 246, 90, 7), Levels(13, 246, 102, 0), Levels(16, 252, 115, -5),
            106,
        ),
        Look(
            "Lift shadow check",
            Levels(5, 250, 76, 10), Levels(5, 250, 76, 10), Levels(5, 250, 76, 10),
            100,
        ),
        Look("Monochrome check", saturation=0),
    )

