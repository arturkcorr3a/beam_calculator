"""pt-BR labels of the NBR 6120 slab layers, by engine description.

Floor coverings and waterproofing (Table 4), fills (Table 7) and ceilings, ducts
and sprinklers (Table 8), named as in the standard.
"""

from typing import Final

COVERING_LABELS: Final[dict[str, str]] = {
    "Simple asphalt felt waterproofing (only felt with 15 percent overlap and "
    "asphalt paint, without leveling layer or mechanical protection)": (
        "Impermeabilização com manta asfáltica simples (sem regularização nem "
        "proteção mecânica)"
    ),
    "Internal raised floor with steel plates, without coating (up to 30 cm height)": (
        "Piso elevado interno com placas de aço, sem revestimento (até 30 cm)"
    ),
    "Internal raised floor with polypropylene plates, without coating "
    "(up to 30 cm height)": (
        "Piso elevado interno com placas de polipropileno, sem revestimento (até 30 cm)"
    ),
    "Floor coverings of residential and commercial buildings "
    "(gamma_{ap-m} = 20 kN/m³)": (
        "Revestimento de piso de edifícios residenciais e comerciais (γ = 20 kN/m³)"
    ),
    "Floor coverings of industrial buildings (gamma_{ap-m} = 34 kN/m³)": (
        "Revestimento de piso de edifícios industriais (γ = 34 kN/m³)"
    ),
    "Roof waterproofing with asphalt felt and mechanical protection, without "
    "coating (gamma_{ap-m} = 18 kN/m³)": (
        "Impermeabilização de cobertura com manta asfáltica e proteção mecânica "
        "(γ = 18 kN/m³)"
    ),
}

CEILING_LABELS: Final[dict[str, str]] = {
    "Mineral fiber ceiling, includes support structure": "Forro de fibra mineral",
    "Drywall ceiling, includes support structure": "Forro de gesso acartonado",
    "Plasterboard ceiling, includes support structure": "Forro de gesso em placas",
    "PVC ceiling, includes support structure": "Forro de PVC",
    "Aluminum plate ceiling, includes support structure": (
        "Forro de placas de alumínio"
    ),
    "Ventilation ducts, without thermal insulation": (
        "Dutos de ventilação, sem isolamento térmico"
    ),
    "Air conditioning ducts, with thermal insulation": (
        "Dutos de ar-condicionado, com isolamento térmico"
    ),
    "Automatic sprinkler distribution network with nominal diameter up to 65 mm": (
        "Rede de sprinklers com diâmetro nominal até 65 mm"
    ),
    "Automatic sprinkler distribution network with nominal diameter up to 80 mm": (
        "Rede de sprinklers com diâmetro nominal até 80 mm"
    ),
}

INFILL_LABELS: Final[dict[str, str]] = {
    "Construction debris, rubble": "Entulho de obra, caliça",
    "Autoclaved aerated concrete blocks": "Blocos de concreto celular autoclavado",
    "Expanded clay": "Argila expandida",
    "Lightweight concrete (with expanded clay)": (
        "Concreto leve (com argila expandida)"
    ),
    "Soil": "Solo",
    "High-density expanded polystyrene (EPS)": (
        "Poliestireno expandido (EPS) de alta densidade"
    ),
}
