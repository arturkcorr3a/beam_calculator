"""Floor covering, ceiling and infill of a new slab, picked from NBR 6120 tables.

Only tabulated materials (and, for the covering, tabulated thicknesses) are
offered: the engine refuses anything else on inclusion. Every layer starts at
"Nenhum".
"""

from collections.abc import Callable, Sequence

from PySide6.QtWidgets import QComboBox, QWidget

from pavement_ui.core.model.records import LayerRecord, SlabLayers
from pavement_ui.core.options import CoveringOption, EngineOptions
from pavement_ui.presentation.formatting.numbers import fmt_length_cm
from pavement_ui.presentation.text.option_labels import OptionKind, label
from pavement_ui.presentation.text.strings import panels as s
from pavement_ui.presentation.widgets.combo_helpers import (
    fill_combo,
    key_combo,
    selected_key,
)
from pavement_ui.presentation.widgets.form_section import FormSection
from pavement_ui.presentation.widgets.unit_spin_box import UnitSpinBox

_LABEL_WIDTH_PX = 132
_NONE_KEY = ""  # the "Nenhum" item of each material combo
_NO_THICKNESS_KEY = "-"  # a covering tabulated without thickness
_MIN_INFILL_CM = 1.0
_MAX_INFILL_CM = 200.0


def _material_label(kind: OptionKind) -> Callable[[str], str]:
    return lambda key: s.LAYER_NONE if key == _NONE_KEY else label(kind, key)


def _thickness_label(key: str) -> str:
    if key == _NO_THICKNESS_KEY:
        return s.LAYER_NO_THICKNESS
    return s.CM_ITEM.format(value=fmt_length_cm(float(key)))


class LayersForm(FormSection):
    """Floor covering with its thickness, ceiling, and infill with its thickness"""

    def __init__(self, options: EngineOptions, parent: QWidget | None = None) -> None:
        super().__init__(s.LAYERS_FORM, _LABEL_WIDTH_PX, parent)
        self._coverings = options.coverings
        self._covering = self._material_combo(
            "slabCovering", [c.key for c in options.coverings], OptionKind.COVERING
        )
        self._covering_thickness = QComboBox()
        self._covering_thickness.setObjectName("slabCoveringThickness")
        self._ceiling = self._material_combo(
            "slabCeiling", options.ceilings, OptionKind.CEILING
        )
        self._infill = self._material_combo(
            "slabInfill", options.infills, OptionKind.INFILL
        )
        self._infill_thickness = UnitSpinBox(
            1, _MIN_INFILL_CM, _MAX_INFILL_CM, s.UNIT_CM
        )
        self._infill_thickness.setObjectName("slabInfillThickness")
        self.add_row(s.LAYER_COVERING, self._covering)
        self.add_row(s.LAYER_COVERING_THICKNESS, self._covering_thickness)
        self.add_row(s.LAYER_CEILING, self._ceiling)
        self.add_row(s.LAYER_INFILL, self._infill)
        self.add_row(s.LAYER_INFILL_THICKNESS, self._infill_thickness, s.LAYERS_HINT)
        self._covering.currentIndexChanged.connect(self._reload_thickness)
        self._infill.currentIndexChanged.connect(self._sync_infill)
        self._reload_thickness()
        self._sync_infill()

    @staticmethod
    def _material_combo(name: str, keys: Sequence[str], kind: OptionKind) -> QComboBox:
        combo = key_combo(name, [_NONE_KEY, *keys], _material_label(kind))
        combo.currentIndexChanged.connect(lambda: combo.setToolTip(combo.currentText()))
        return combo

    def _covering_option(self) -> CoveringOption | None:
        key = selected_key(self._covering)
        return next((c for c in self._coverings if c.key == key), None)

    def _reload_thickness(self) -> None:
        covering = self._covering_option()
        thicknesses = () if covering is None else covering.thicknesses_cm
        keys = [_NO_THICKNESS_KEY if t is None else str(t) for t in thicknesses]
        fill_combo(self._covering_thickness, keys, _thickness_label)
        self._covering_thickness.setEnabled(any(t is not None for t in thicknesses))

    def _sync_infill(self) -> None:
        self._infill_thickness.setEnabled(selected_key(self._infill) != _NONE_KEY)

    def _covering_record(self) -> LayerRecord | None:
        covering = self._covering_option()
        if covering is None:
            return None
        key = selected_key(self._covering_thickness)
        if key is None or key == _NO_THICKNESS_KEY:
            return LayerRecord(covering.key, None)
        return LayerRecord(covering.key, float(key))

    def _infill_record(self) -> LayerRecord | None:
        key = selected_key(self._infill)
        if not key:
            return None
        return LayerRecord(key, self._infill_thickness.value())

    def layers(self) -> SlabLayers:
        """The layers as selected (all materials come from the engine's catalogue)"""
        return SlabLayers(
            covering=self._covering_record(),
            ceiling_key=selected_key(self._ceiling) or None,
            infill=self._infill_record(),
        )
