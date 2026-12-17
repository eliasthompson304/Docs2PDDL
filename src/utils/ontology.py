"""Domain definitions, independent of arithmetic and planning."""

from dataclasses import dataclass, field
from typing import Any

Atom = tuple[str, ...]


def validate_action_effects(
    name: str, preconditions: list[Atom], add_effects: list[Atom], delete_effects: list[Atom]
) -> None:
    additions = set(add_effects)
    if additions.intersection(delete_effects):
        raise ValueError(f"{name}: conflicting effects")
    overlap = additions.intersection(preconditions)
    if overlap:
        atoms = ", ".join(f"({' '.join(atom)})" for atom in sorted(overlap))
        raise ValueError(f"{name}: atom appears in both preconditions and add effects: {atoms}")


@dataclass(frozen=True)
class Type:
    name: str
    parent: str | None = None


@dataclass(frozen=True)
class Predicate:
    name: str
    types: tuple[str, ...]
    mutable: bool

    @property
    def arity(self) -> int:
        return len(self.types)


@dataclass
class Action:
    name: str
    parameters: dict[str, str]  # Variable name (without '?') -> type name
    preconditions: list[Atom] = field(default_factory=list)
    add_effects: list[Atom] = field(default_factory=list)
    delete_effects: list[Atom] = field(default_factory=list)


@dataclass
class Ontology:
    types: dict[str, Type] = field(default_factory=dict)
    predicates: dict[str, Predicate] = field(default_factory=dict)
    actions: dict[str, Action] = field(default_factory=dict)

    def add_type(self, type_: Type) -> None:
        if type_.name in self.types:
            raise ValueError(f"Duplicate type: {type_.name}")
        self.types[type_.name] = type_

    def add_predicate(self, predicate: Predicate) -> None:
        if predicate.name in self.predicates:
            raise ValueError(f"Duplicate predicate: {predicate.name}")
        self.predicates[predicate.name] = predicate

    def add_action(self, action: Action) -> None:
        if action.name in self.actions:
            raise ValueError(f"Duplicate action: {action.name}")
        self.actions[action.name] = action

    def is_subtype(self, actual: str, expected: str) -> bool:
        """True when actual == expected or inherits from expected."""
        visited: set[str] = set()
        current: str | None = actual
        while current is not None and current not in visited:
            if current == expected:
                return True
            visited.add(current)
            type_ = self.types.get(current)
            current = type_.parent if type_ else None
        return False

    def validate(self) -> None:
        for name, type_ in self.types.items():
            if type_.parent is not None and type_.parent not in self.types:
                raise ValueError(f"Unknown parent for {name}: {type_.parent}")
            visited = set()
            cursor = name
            while cursor is not None:
                if cursor in visited:
                    raise ValueError(f"Inheritance cycle at {cursor}")
                visited.add(cursor)
                cursor = self.types[cursor].parent
        for pred in self.predicates.values():
            if any(t not in self.types for t in pred.types):
                raise ValueError(f"Unknown signature type in predicate {pred.name}")
        for action in self.actions.values():
            if not action.parameters:
                raise ValueError(f"{action.name}: no parameters")
            for var, typ in action.parameters.items():
                if not var or var.startswith("?") or typ not in self.types:
                    raise ValueError(f"{action.name}: invalid parameter {var}:{typ}")
            for group in ("preconditions", "add_effects", "delete_effects"):
                for atom in getattr(action, group):
                    if not atom or atom[0] not in self.predicates:
                        raise ValueError(f"{action.name}: unknown predicate in {atom}")
                    pred = self.predicates[atom[0]]
                    if len(atom) - 1 != len(pred.types):
                        raise ValueError(f"{action.name}: wrong arity for {atom}")
                    if group != "preconditions" and not pred.mutable:
                        raise ValueError(f"{action.name}: immutable effect {atom}")
                    for arg, expected in zip(atom[1:], pred.types):
                        if not arg.startswith("?") or arg[1:] not in action.parameters:
                            raise ValueError(f"{action.name}: unbound variable {arg}")
                        if not self.is_subtype(action.parameters[arg[1:]], expected):
                            raise ValueError(f"{action.name}: {arg} incompatible with {pred.name}")
            if set(action.add_effects) & set(action.delete_effects):
                raise ValueError(f"{action.name}: conflicting effects")

    def to_dict(self) -> dict[str, Any]:
        return {
            "types": {
                name: {"name": obj.name, "parent": obj.parent} for name, obj in self.types.items()
            },
            "predicates": {
                name: {"name": obj.name, "types": list(obj.types), "mutable": obj.mutable}
                for name, obj in self.predicates.items()
            },
            "actions": {
                name: {
                    "name": obj.name,
                    "parameters": obj.parameters,
                    **{
                        key: [list(atom) for atom in getattr(obj, key)]
                        for key in ("preconditions", "add_effects", "delete_effects")
                    },
                }
                for name, obj in self.actions.items()
            },
        }
