"""The sign-in flows FleetLedger runs on Ships: its own sign-in files (ship/signins/)
and those of every toolkit that loads (contracts/toolkit.md).

`ship-fleet login` and `logout`, and the web UI's sign-ins, name a flow here, so a
toolkit's sign-in is driven as FleetLedger's own are: the same contract
(contracts/signin.schema.json), the same engine, the same checks after it. A toolkit
that does not load has no flows, and a toolkit's flow is offered only on a Ship its
only_tags allow, as its tools are (catalogue.check_allowed). `all` stays
FleetLedger's own sign-ins.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from fleetledger import toolkits
from fleetledger.concierge import providers
from fleetledger.concierge.providers import Provider
from fleetledger.errors import NotFound
from fleetledger.inventory import Inventory, Ship


@dataclass(frozen=True)
class Flows:
    known: Mapping[str, Provider]  # flow id -> provider: FleetLedger's own, then toolkits'
    toolkits: Mapping[str, Any] = field(default_factory=dict)  # id -> toolkits.Toolkit
    broken: Mapping[str, str] = field(default_factory=dict)  # toolkit id -> why not loaded

    @classmethod
    def load(cls, repo_factory: Callable[[], Any], inventory: Inventory | None) -> Flows:
        """The flows, with the toolkits ships.toml names that load (none: no checkout
        is read for them)."""
        if inventory is None or not toolkits.configured(inventory):
            return cls(providers.load_all())
        from fleetledger.catalogue import Catalogue

        catalogue = Catalogue.from_repo(repo_factory(), inventory)
        kits = dict(catalogue.toolkits)
        return cls(providers.load_all(toolkits=kits.values()), kits, dict(catalogue.broken))

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(self.known)

    def resolve(self, names: list[str] | str) -> list[Provider]:
        """Providers for service names, as providers.resolve; an unknown one is refused,
        saying which toolkits did not load (their sign-ins are unknown until they do)."""
        try:
            return providers.resolve(names, known=self.known)
        except NotFound as exc:
            if not self.broken:
                raise
            kits = ", ".join(sorted(self.broken))
            raise NotFound(exc.message, hint=f"Toolkit {kits} did not load, so its sign-ins "
                           f"are not known: ship-fleet toolkit check "
                           f"{sorted(self.broken)[0]}") from exc

    def why_not(self, provider: Provider, inventory: Inventory, ship: Ship) -> str | None:
        """Why this Ship may not run the flow (its toolkit's only_tags), or None."""
        if provider.toolkit is None:
            return None
        from fleetledger.toolkitpush import why_not

        kit = self.toolkits.get(provider.toolkit)
        return why_not(kit.config if kit is not None else None,
                       inventory.effective_tags(ship), ship.name)
