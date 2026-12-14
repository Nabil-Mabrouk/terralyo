"""Registry of the geographic sources World Factory is allowed to use.

Each entry is checked at the dataset level (docs/world-factory/docs/04-geospatial.md):
licence, attribution, usage limits. Verified on 2026-12-13 on data.gouv.fr and
cartes.gouv.fr (ADR-terralyo-0006). Anything not listed here is never contacted.

Licence Ouverte 2.0 (Etalab): reuse, derived works, redistribution and
commercial use allowed; attribution = source (at least the licensor's name)
and the date of the last update of the information reused.
"""

from dataclasses import dataclass

LICENCE_OUVERTE_2 = "etalab-2.0"
LICENCE_URL = "https://www.data.gouv.fr/pages/legal/licences/etalab-2.0/"
GEOPF_HOST = "data.geopf.fr"


@dataclass(frozen=True)
class Source:
    source_id: str
    name: str
    licensor: str
    dataset: str
    license_ref: str
    license_url: str
    dataset_url: str
    # Requests per second per IP published by the provider; we stay well under it.
    provider_rate_limit_per_s: float
    note: str = ""

    def attribution(self, updated: str | None) -> str:
        """Licence Ouverte 2.0 mention: licensor + dataset + last update date."""
        when = f", mise à jour : {updated}" if updated else ", date de mise à jour non communiquée"
        return f"{self.licensor} — {self.dataset}{when} (Licence Ouverte 2.0)"

    def wire(self) -> dict:
        return {"source_id": self.source_id, "name": self.name, "licensor": self.licensor,
                "dataset": self.dataset, "license_ref": self.license_ref,
                "license_url": self.license_url, "dataset_url": self.dataset_url}


SOURCES: dict[str, Source] = {s.source_id: s for s in (
    Source(
        source_id="ign-geocodage",
        name="Géocodage de la Géoplateforme",
        licensor="IGN",
        dataset="Base Adresse Nationale via le service de géocodage de la Géoplateforme",
        license_ref=LICENCE_OUVERTE_2, license_url=LICENCE_URL,
        dataset_url="https://www.data.gouv.fr/datasets/base-adresse-nationale",
        provider_rate_limit_per_s=50,
        note="Recherche à la validation, jamais en autocomplétion à chaque frappe.",
    ),
    Source(
        source_id="ign-bdtopo",
        name="BD TOPO (WFS Géoplateforme)",
        licensor="IGN",
        dataset="BD TOPO®",
        license_ref=LICENCE_OUVERTE_2, license_url=LICENCE_URL,
        dataset_url="https://www.data.gouv.fr/datasets/bd-topo-r",
        provider_rate_limit_per_s=30,
    ),
    Source(
        source_id="ign-rgealti",
        name="RGE ALTI® (calcul altimétrique Géoplateforme)",
        licensor="IGN",
        dataset="RGE ALTI®",
        license_ref=LICENCE_OUVERTE_2, license_url=LICENCE_URL,
        dataset_url="https://www.data.gouv.fr/datasets/rge-alti-r",
        provider_rate_limit_per_s=5,
        note="Plus mis à jour depuis 2024 ; zones ZICAD sans donnée (-99999).",
    ),
    Source(
        source_id="ign-lidarhd",
        name="LiDAR HD® — modèle numérique de hauteur (WMS-Raster Géoplateforme)",
        licensor="IGN",
        dataset="LiDAR HD® MNH 50 cm (couche IGNF_LIDAR-HD_MNH)",
        license_ref=LICENCE_OUVERTE_2, license_url=LICENCE_URL,
        dataset_url="https://www.data.gouv.fr/datasets/nuages-de-points-lidar-hd",
        provider_rate_limit_per_s=10,
        note="Hauteur au-dessus du sol tous les 50 cm ; couverture nationale en cours.",
    ),
    Source(
        source_id="ign-bdortho",
        name="BD ORTHO® (WMS-Raster Géoplateforme)",
        licensor="IGN",
        dataset="BD ORTHO® 20 cm (couche HR.ORTHOIMAGERY.ORTHOPHOTOS)",
        license_ref=LICENCE_OUVERTE_2, license_url=LICENCE_URL,
        dataset_url="https://www.data.gouv.fr/datasets/bd-ortho-r",
        provider_rate_limit_per_s=10,
        note="Photographie aérienne ; date de prise de vue par département, non "
             "renvoyée par le service.",
    ),
)}

# A point typed or clicked by the user, not produced by a geocoder.
MANUAL_POINT = "manual-point"
