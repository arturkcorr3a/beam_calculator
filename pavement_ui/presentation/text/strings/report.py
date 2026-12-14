"""Texts of the design reports of beams and slabs (shown and exported to PDF)."""

from typing import Final

# --- common -------------------------------------------------------------------
BEAM_REPORT_TITLE: Final = "Relatório de dimensionamento — Viga {id}"
SLAB_REPORT_TITLE: Final = "Relatório de dimensionamento — Laje {id}"
COL_ITEM: Final = "Item"
COL_VALUE: Final = "Valor"
TOTAL: Final = "Total"
LEFT: Final = "esq."
RIGHT: Final = "dir."
NONE: Final = "—"

# --- beam: 1 geometry ---------------------------------------------------------
GEOMETRY: Final = "1. Geometria"
FIG_GEOMETRY: Final = (
    "Elevação da viga com os pilares e seção transversal (cotas em cm)."
)
ROW_SECTION: Final = "Seção b × h"
ROW_PRE_SIZED_HEIGHT: Final = "Altura pré-dimensionada"
HEIGHT_RAISED: Final = "Altura elevada de {from_} para {to} cm: {reason}."
HEIGHT_RAISE_REASONS: Final[dict[str, str]] = {
    "DeformationLimitExceededError": "flecha diferida acima do limite (ELS-DEF)",
    "ReinforcementAreaExceededError": "armadura longitudinal acima da máxima",
    "StrutCrushingError": "esmagamento da biela comprimida",
    "NoReinforcementLayoutError": "nenhum arranjo de barras cabe e ancora na seção",
    "MaxLayersExceededError": "barras exigem mais camadas que o máximo",
    "NoStirrupLayoutError": "nenhum estribo atende a armadura transversal",
    "SkinReinforcementNoRoomError": "sem espaço para a armadura de pele",
}  # by engine error class name; an unknown name is shown as it is
ROW_PILLARS: Final = "Pilares"
ROW_COVER: Final = "Cobrimento nominal"
ROW_CONCRETE: Final = "Concreto"
ROW_STEEL: Final = "Aço"
CONCRETE_VALUE: Final = "{name} (f_ck = {fck} MPa)"
STEEL_VALUE: Final = "{name} (f_yk = {fyk} MPa)"

# --- beam: 2 loads ------------------------------------------------------------
LOADS: Final = "2. Carregamento"
LOADS_TEXT: Final = (
    "Cargas uniformes por vão, em valores característicos. g: permanente; q: variável."
)
COL_SPAN: Final = "Vão"
COL_SOURCE: Final = "Origem"
COL_G: Final = "g (kN/m)"
COL_Q: Final = "q (kN/m)"
SOURCE_OWN_WEIGHT: Final = "Peso próprio da viga"
SOURCE_WALL: Final = "Parede"
SOURCE_SLAB: Final = "Reação da laje {id}"
SOURCE_CUSTOM: Final = "Carga adicional"
SPAN_NAME: Final = "{index} ({start} – {end})"
FIG_LOADS: Final = "Esquema de cargas por vão em kN/m (g abaixo, q acima, em escala)."
LOAD_LABEL: Final = "g = {g}\nq = {q}"

# --- beam: 3 analysis ---------------------------------------------------------
ANALYSIS: Final = "3. Análise estrutural"
ANALYSIS_TEXT: Final = "Esforços característicos para a carga total g + q."
REACTIONS: Final = "Reações nos pilares"
COL_SUPPORT: Final = "Pilar"
COL_X: Final = "x (m)"
COL_REACTION: Final = "R (kN)"
FIG_SHEAR: Final = "Diagrama de esforço cortante V (kN)."
FIG_MOMENT: Final = "Diagrama de momento fletor M (kN·m), positivo abaixo do eixo."

# --- beam: 4 design -----------------------------------------------------------
DESIGN: Final = "4. Dimensionamento"
PROPERTIES: Final = "4.1 Propriedades de cálculo"
ROW_FCD: Final = "f_cd"
ROW_FCTM: Final = "f_ct,m"
ROW_FCTD: Final = "f_ctd"
ROW_ECS: Final = "E_cs"
ROW_FYD: Final = "f_yd"
ROW_FYWD: Final = "f_ywd"
ROW_AS_MIN: Final = "A_s,mín (tracionada)"
ROW_AS_MAX: Final = "A_s,máx (total)"
POINTS: Final = "4.2 Pontos de dimensionamento"
COL_POINT: Final = "Ponto"
COL_VK: Final = "V_k (kN)"
COL_MK: Final = "M_k (kN·m)"
COL_D: Final = "d (cm)"
BENDING: Final = "4.3 Flexão"
COL_Y: Final = "y (cm)"
COL_Y_MAX: Final = "y_lim (cm)"
COL_AS_REQ: Final = "A_s,nec (cm²)"
COL_TENSION: Final = "Armadura tracionada"
COL_AS_EF: Final = "A_s,ef (cm²)"
COL_COMPRESSION: Final = "Armadura comprimida"
ANCHORAGE: Final = "4.4 Ancoragem"
COL_SHIFT: Final = "a_l (cm)"
COL_LAYER: Final = "Camada"
COL_SIDE: Final = "Lado"
COL_LB: Final = "l_b (cm)"
COL_LB_NEC: Final = "l_b,nec (cm)"
COL_ANCHORAGE: Final = "Ancoragem"
ANCHORAGE_STRAIGHT: Final = "reta"
ANCHORAGE_HOOKED: Final = "com gancho"
ANCHORAGE_CLAMPED: Final = "gancho + {clamps} (grampos)"
CLAMPS: Final = "Grampos nos apoios extremos"
COL_RSD: Final = "R_sd (kN)"
COL_L_AVAILABLE: Final = "l_disp (cm)"
COL_RSC: Final = "R_sc (kN)"
COL_ASC_REQ: Final = "A_sc,nec (cm²)"
COL_CLAMPS: Final = "Grampos"
COL_ASC_EF: Final = "A_sc,ef (cm²)"
COL_LC: Final = "l_c (cm)"
STIRRUPS: Final = "4.5 Estribos"
COL_VSD: Final = "V_Sd (kN)"
COL_VRD2: Final = "V_Rd2 (kN)"
COL_VC: Final = "V_c (kN)"
COL_VSW: Final = "V_sw (kN)"
COL_RATIO_REQ: Final = "(A_sw/s)_nec (cm²/m)"
COL_RATIO_MIN: Final = "(A_sw/s)_mín (cm²/m)"
COL_STIRRUP: Final = "Estribos"
COL_RATIO_EF: Final = "(A_sw/s)_ef (cm²/m)"
COL_S_MAX: Final = "s_máx (cm)"
STIRRUP_ZONES: Final = "Zonas de estribos"
COL_STRETCH: Final = "Trecho (m)"
COL_SPACING: Final = "s (cm)"
STRETCH: Final = "{start} – {end}"
SKIN: Final = "4.6 Armadura de pele"
SKIN_NOT_REQUIRED: Final = (
    "Dispensada: a viga tem altura de até 60 cm (NBR 6118 §17.3.5.2.3)."
)
SKIN_TEXT: Final = (
    "Barras em cada face lateral da alma, entre as barras inferiores e as "
    "superiores, contínuas ao longo de toda a viga (PELE)."
)
COL_SKIN_REQ: Final = "A_s,pele,nec (cm²/face)"
COL_SKIN_BARS: Final = "Barras por face"
COL_SKIN_EF: Final = "A_s,pele,ef (cm²/face)"
COL_SKIN_BAND: Final = "Faixa y (cm)"
SKIN_ANCHORAGE_TEXT: Final = (
    "Ancoragem nos pilares extremos, a partir da face interna: barras retas "
    "ou, se não couberem, com gancho de 90° dobrado no plano horizontal, para "
    "dentro da alma (A_s,calc / A_s,ef = A_s,pele,nec / A_s,pele,ef; "
    "NBR 6118 §9.4.2.5)."
)
COL_PILLAR: Final = "Pilar"
COL_BOND_ZONE: Final = "Aderência"
COL_SKIN_AVAILABLE: Final = "Disponível (cm)"
BOND_GOOD: Final = "boa"
BOND_POOR: Final = "má"
BARS: Final = "4.7 Resumo das armaduras longitudinais"
BARS_TEXT: Final = (
    "Comprimentos da parte reta, medidos do ponto central (ponto de "
    "dimensionamento; meio da barra, nas de montagem e de pele) até cada ponta. "
    "Os ganchos somam ao comprimento de corte."
)
COL_MARK: Final = "Posição"
COL_BARS: Final = "Barras"
COL_FACE: Final = "Face / camada"
COL_CENTER: Final = "x central (m)"
COL_LEFT: Final = "Comp. esq. (cm)"
COL_RIGHT: Final = "Comp. dir. (cm)"
COL_HOOKS: Final = "Ganchos (cm)"
COL_CUT: Final = "Comp. de corte (cm)"
FACE_BOTTOM: Final = "inferior"
FACE_TOP: Final = "superior"
FACE_LAYER: Final = "{face} · camada {layer}"
FACE_CONSTRUCTION: Final = "{face} · montagem"
FACE_SKIN: Final = "laterais (PELE)"
CLAMP_TABLE_TEXT: Final = (
    "Grampos em U que completam a ancoragem das barras nos apoios extremos. "
    "A dobra fica na ponta das barras ancoradas; as duas pernas seguem para "
    "dentro da viga."
)
COL_END: Final = "Extremo"
COL_BEND: Final = "x da dobra (m)"
COL_LEG: Final = "Perna (cm)"
COL_WIDTH: Final = "Largura (cm)"

# --- beam: 5 deflection -------------------------------------------------------
BEAM_DEFLECTION: Final = "5. Verificação de deformação (ELS-DEF)"
DEFLECTION_TEXT: Final = (
    "Flecha no ponto de dimensionamento de maior flecha de cada vão. "
    "f_∞ = (1 + α_f)·f_i "
    "(NBR 6118 §17.3.2.1.2); limite ℓ/250 de aceitabilidade sensorial visual "
    "(NBR 6118 Tabela 13.3)."
)
COL_MS: Final = "M_s (kN·m)"
COL_MR: Final = "M_r (kN·m)"
COL_STAGE: Final = "Estádio"
COL_INERTIA: Final = "I_eq (cm⁴)"
COL_IMMEDIATE: Final = "f_i (cm)"
COL_LONG_TERM: Final = "f_∞ (cm)"
COL_LIMIT: Final = "ℓ/250 (cm)"
COL_VERDICT: Final = "Verificação"
STAGE_I: Final = "I"
STAGE_II: Final = "II"

# --- beam: 6 consumption ------------------------------------------------------
CONSUMPTION: Final = "6. Consumo de materiais"
CONSUMPTION_TEXT: Final = "Valores líquidos, sem perdas."
ROW_CONCRETE_VOLUME: Final = "Concreto"
ROW_FORMWORK: Final = "Fôrma"
ROW_STEEL_MASS: Final = "Aço"

# --- slab ---------------------------------------------------------------------
SLAB_GEOMETRY: Final = "1. Geometria"
FIG_PLAN: Final = "Planta da laje com as vigas de apoio e os pilares (cotas em cm)."
ROW_DIMENSIONS: Final = "Dimensões entre eixos lx × ly"
ROW_EFFECTIVE: Final = "Vãos efetivos lx,ef × ly,ef"
ROW_THICKNESS: Final = "Espessura h"
ROW_TYPE: Final = "Tipo"
SLAB_LOADS: Final = "2. Carregamento"
COL_LOAD: Final = "Carga"
COL_DESCRIPTION: Final = "Descrição"
COL_KN_M2: Final = "Valor (kN/m²)"
ROW_OWN_WEIGHT: Final = "Peso próprio"
OWN_WEIGHT_DESCRIPTION: Final = "Concreto armado, h = {h} cm"
FINISH_TOP: Final = "Revestimento de piso"
FINISH_CEILING: Final = "Forro"
FINISH_INFILL: Final = "Enchimento"
FINISH_WITH_THICKNESS: Final = "{name}, {thickness} cm"
ROW_G_TOTAL: Final = "Permanente total g"
ROW_Q_USAGE: Final = "Variável q (uso)"
ROW_SERVICE: Final = "Carga quase permanente (serviço)"
SLAB_ANALYSIS: Final = "3. Análise estrutural"
FIG_SUPPORTS: Final = (
    "Condições de apoio (engaste hachurado) e charneiras, com a viga e a área "
    "de cada região (vãos efetivos em cm)."
)
REACTIONS_TEXT: Final = (
    "Carga linear passada a cada viga: carga da laje × área da região ÷ "
    "comprimento da borda."
)
COL_EDGE: Final = "Borda"
COL_BEAM: Final = "Viga"
COL_CONDITION: Final = "Apoio"
COL_AREA: Final = "Área (m²)"
SLAB_DEFLECTION: Final = "4. Verificação de deformação (ELS-DEF)"

# --- export -------------------------------------------------------------------
EXPORT_PDF: Final = "Exportar PDF…"
EXPORT_PAVEMENT: Final = "Exportar relatório (PDF)…"
EXPORT_BUNDLE: Final = "Baixar tudo (ZIP)…"
BEAM_FILE_NAME: Final = "relatorio_{id}.pdf"
SLAB_FILE_NAME: Final = "relatorio_{id}.pdf"
PAVEMENT_FILE_NAME: Final = "relatorio_{name}.pdf"
PDF_TITLE_PAVEMENT: Final = "Relatório de dimensionamento — {name}"

# --- pavement report ----------------------------------------------------------
PAVEMENT_REPORT_TITLE: Final = "Relatório de dimensionamento — {name}"
PAVEMENT_SUMMARY: Final = "Resumo"
PAVEMENT_SUMMARY_TEXT: Final = (
    "{beams} vigas e {slabs} lajes. Cada elemento tem o seu relatório nas "
    "páginas seguintes; o pavimento termina com o consumo de materiais das vigas."
)
QUANTITIES: Final = "Consumo de materiais das vigas"
QUANTITIES_TEXT: Final = (
    "Só as vigas, em valores líquidos: sem perdas, lajes e pilares."
)
COL_DIAMETER: Final = "Φ (mm)"
COL_LENGTH_M: Final = "Comprimento (m)"
COL_MASS: Final = "Massa (kg)"
COL_STEEL: Final = "Aço (kg)"
COL_CONCRETE: Final = "Concreto (m³)"
COL_FORMWORK: Final = "Fôrma (m²)"

# --- budget -------------------------------------------------------------------
BUDGET_REPORT_TITLE: Final = "Orçamento das vigas — {name}"
BUDGET_FILE_NAME: Final = "orcamento_{name}.pdf"
BUDGET_TEXT: Final = (
    "Custo de material só das vigas, em valores líquidos: sem perdas, lajes, "
    "pilares, fôrma e mão de obra."
)
BUDGET_REFERENCES: Final = "Referências de preço"
STEEL_REFERENCE: Final = "{reference}"
CONCRETE_REFERENCE: Final = "Preço informado pelo usuário em {date}"
BUDGET_STEEL: Final = "Aço {grade}"
BUDGET_STEEL_TEXT: Final = (
    "Insumo dobrado e cortado quando o SINAPI o tem para a bitola; senão, vergalhão."
)
BUDGET_CONCRETE: Final = "Concreto"
BUDGET_SUMMARY: Final = "Resumo"
COL_SINAPI: Final = "Insumo SINAPI"
COL_PRICE_KG: Final = "R$/kg"
COL_PRICE_M3: Final = "R$/m³"
COL_COST: Final = "Custo (R$)"
COL_CLASS: Final = "Classe"
COL_VOLUME: Final = "Volume (m³)"
DATE_TIME_FORMAT: Final = "%d/%m/%Y %H:%M"
