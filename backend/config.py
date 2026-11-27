from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SLOTS_PATH = PROJECT_ROOT / "config" / "slots.json"


@dataclass(frozen=True)
class SlotConfig:
    name: str
    label: str
    model: str
    systemPrompt: str
    promptFile: Path
    options: dict[str, Any] = field(default_factory=dict)


def resolveProjectPath(rawPath: str) -> Path:
    path = Path(rawPath)
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def loadSlots(slotsPath: Path = DEFAULT_SLOTS_PATH) -> dict[str, SlotConfig]:
    if not slotsPath.exists():
        raise FileNotFoundError(f"Slots config not found: {slotsPath}")

    with slotsPath.open("r", encoding="utf-8") as f:
        rawData = json.load(f)

    if not isinstance(rawData, dict) or not rawData:
        raise ValueError("slots.json must contain a non-empty object mapping slot names to configs.")

    slots: dict[str, SlotConfig] = {}

    for slotName, entry in rawData.items():
        if not isinstance(slotName, str) or not slotName.strip():
            raise ValueError("Each slot key must be a non-empty string.")
        if not isinstance(entry, dict):
            raise ValueError(f"Slot '{slotName}' config must be a JSON object.")

        model = entry.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError(f"Slot '{slotName}' is missing a valid 'model' string.")

        promptFileRaw = entry.get("prompt_file")
        if not isinstance(promptFileRaw, str) or not promptFileRaw.strip():
            raise ValueError(f"Slot '{slotName}' is missing a valid 'prompt_file' path.")

        promptPath = resolveProjectPath(promptFileRaw)
        if not promptPath.exists():
            raise FileNotFoundError(f"Prompt file for slot '{slotName}' not found: {promptPath}")

        systemPrompt = promptPath.read_text(encoding="utf-8").strip()

        label = entry.get("label")
        if not isinstance(label, str) or not label.strip():
            label = slotName

        options = entry.get("options", {})
        if not isinstance(options, dict):
            raise ValueError(f"Slot '{slotName}' 'options' must be an object if provided.")

        slots[slotName] = SlotConfig(
            name=slotName,
            label=label.strip(),
            model=model.strip(),
            systemPrompt=systemPrompt,
            promptFile=promptPath,
            options=options,
        )

    return slots


def getSlot(slotName: str, slotsPath: Path = DEFAULT_SLOTS_PATH) -> SlotConfig:
    slots = loadSlots(slotsPath)
    if slotName not in slots:
        raise KeyError(f"Unknown slot '{slotName}'. Available slots: {', '.join(slots.keys())}")
    return slots[slotName]