"""Cohetes de ejemplo estables, con nombres y medidas inventados.

Los cohetes son diseños propios, no modelos comerciales. Los motores sí son los
del catálogo: cada ejemplo indica cuál usa y toma de él las masas y la longitud.
En todos el CG queda más cerca de la punta que el CP. El margen de los sólidos está
entre 1 y 2 calibres durante el ascenso; el de los de agua, al despegar, y aumenta
mientras expulsan el agua.
Los de agua suben entre 20 y 75 m, según el modelo.
"""

from dataclasses import dataclass, replace

from propulsion.solid import SolidDesign
from propulsion.water import WaterRocket


@dataclass(frozen=True)
class SolidExample:
    """Cohete de combustible sólido pensado para un motor.

    Attributes:
        motor: Nombre del motor en el catálogo.
        design: Componentes del cohete. Sus datos del motor no se usan: los
            pone `get_example_design`.
    """

    motor: str
    design: SolidDesign


# La masa seca suma la botella, un tubo de cartulina, la ojiva y los alerones.
WATER_EXAMPLES = {
    "Gota Veloz": WaterRocket(
        bottle_volume_l=1, water_volume_l=0.3, gauge_pressure_bar=5, nozzle_diameter_m=0.0215,
        dry_mass_kg=0.11, counterweight_kg=0.06, length_m=1.05, body_diameter_m=0.085, cd=0.35,
        nose_length_m=0.13, nose_mass_kg=0.02, fin_count=4, fin_root_chord_m=0.14,
        fin_tip_chord_m=0.08, fin_span_m=0.12, fin_sweep_m=0.07, fin_mass_kg=0.026,
    ),
    "Delfín": WaterRocket(
        bottle_volume_l=2, water_volume_l=0.6, gauge_pressure_bar=6, nozzle_diameter_m=0.009,
        dry_mass_kg=0.18, counterweight_kg=0.15, length_m=1.5, body_diameter_m=0.11, cd=0.35,
        nose_length_m=0.2, nose_mass_kg=0.03, fin_count=3, fin_root_chord_m=0.16,
        fin_tip_chord_m=0.16, fin_span_m=0.17, fin_sweep_m=0, fin_mass_kg=0.041,
    ),
    "Géiser": WaterRocket(
        bottle_volume_l=2, water_volume_l=0.7, gauge_pressure_bar=6, nozzle_diameter_m=0.0215,
        dry_mass_kg=0.18, counterweight_kg=0.12, length_m=1.5, body_diameter_m=0.11, cd=0.35,
        nose_length_m=0.18, nose_mass_kg=0.03, fin_count=4, fin_root_chord_m=0.18,
        fin_tip_chord_m=0, fin_span_m=0.2, fin_sweep_m=0.18, fin_mass_kg=0.036,
    ),
    "Tsunami": WaterRocket(
        bottle_volume_l=3, water_volume_l=1, gauge_pressure_bar=7, nozzle_diameter_m=0.0215,
        dry_mass_kg=0.27, counterweight_kg=0.15, length_m=1.8, body_diameter_m=0.125, cd=0.35,
        nose_length_m=0.22, nose_mass_kg=0.04, fin_count=4, fin_root_chord_m=0.2,
        fin_tip_chord_m=0.14, fin_span_m=0.21, fin_sweep_m=0.1, fin_mass_kg=0.071,
    ),
}

SOLID_EXAMPLES = {
    "Chispa": SolidExample("Estes A8", SolidDesign(
        airframe_mass_kg=0.032, payload_mass_kg=0, payload_position_m=0.2, length_m=0.30,
        body_diameter_m=0.025, cd=0.55, nose_length_m=0.07, nose_mass_kg=0.006, fin_count=3,
        fin_root_chord_m=0.045, fin_tip_chord_m=0.025, fin_span_m=0.035, fin_sweep_m=0.02,
        fin_mass_kg=0.005,
    )),
    "Colibrí": SolidExample("Estes B6", SolidDesign(
        airframe_mass_kg=0.0374, payload_mass_kg=0, payload_position_m=0.25, length_m=0.36,
        body_diameter_m=0.025, cd=0.55, nose_length_m=0.08, nose_mass_kg=0.007, fin_count=4,
        fin_root_chord_m=0.034, fin_tip_chord_m=0, fin_span_m=0.026, fin_sweep_m=0.034,
        fin_mass_kg=0.0034,
    )),
    "Halcón": SolidExample("Estes C6", SolidDesign(
        airframe_mass_kg=0.0438, payload_mass_kg=0, payload_position_m=0.3, length_m=0.45,
        body_diameter_m=0.025, cd=0.5, nose_length_m=0.09, nose_mass_kg=0.008, fin_count=3,
        fin_root_chord_m=0.029, fin_tip_chord_m=0.019, fin_span_m=0.022, fin_sweep_m=0.019,
        fin_mass_kg=0.0028,
    )),
    "Mensajero": SolidExample("Estes C11", SolidDesign(
        airframe_mass_kg=0.067, payload_mass_kg=0.02, payload_position_m=0.34, length_m=0.48,
        body_diameter_m=0.034, cd=0.55, nose_length_m=0.10, nose_mass_kg=0.012, fin_count=4,
        fin_root_chord_m=0.029, fin_tip_chord_m=0.029, fin_span_m=0.023, fin_sweep_m=0,
        fin_mass_kg=0.004,
    )),
    "Centella": SolidExample("Estes D12", SolidDesign(
        airframe_mass_kg=0.092, payload_mass_kg=0, payload_position_m=0.4, length_m=0.60,
        body_diameter_m=0.034, cd=0.5, nose_length_m=0.12, nose_mass_kg=0.013, fin_count=3,
        fin_root_chord_m=0.044, fin_tip_chord_m=0.022, fin_span_m=0.031, fin_sweep_m=0.031,
        fin_mass_kg=0.0047,
    )),
    "Cóndor": SolidExample("Estes F15", SolidDesign(
        airframe_mass_kg=0.228, payload_mass_kg=0.03, payload_position_m=0.55, length_m=0.85,
        body_diameter_m=0.056, cd=0.55, nose_length_m=0.18, nose_mass_kg=0.04, fin_count=4,
        fin_root_chord_m=0.066, fin_tip_chord_m=0.033, fin_span_m=0.039, fin_sweep_m=0.02,
        fin_mass_kg=0.015,
    )),
    "Relámpago": SolidExample("AeroTech F67W", SolidDesign(
        airframe_mass_kg=0.2825, payload_mass_kg=0, payload_position_m=0.6, length_m=0.90,
        body_diameter_m=0.041, cd=0.45, nose_length_m=0.20, nose_mass_kg=0.04, fin_count=3,
        fin_root_chord_m=0.052, fin_tip_chord_m=0.026, fin_span_m=0.032, fin_sweep_m=0.039,
        fin_mass_kg=0.0125,
    )),
    "Supersónico": SolidExample("Jaguar I Supersonic", SolidDesign(
        airframe_mass_kg=12, payload_mass_kg=1.5, payload_position_m=1.65, length_m=2.4,
        body_diameter_m=0.168, cd=0.45, nose_length_m=0.6, nose_mass_kg=1.5, fin_count=4,
        fin_root_chord_m=0.30, fin_tip_chord_m=0.12, fin_span_m=0.16, fin_sweep_m=0.18,
        fin_mass_kg=1.6,
    )),
}


def get_example_design(example, motor):
    """Completa un cohete de ejemplo con los datos de su motor.

    Args:
        example: `SolidExample` que se completa.
        motor: `Motor` del catálogo que corresponde a `example.motor`.

    Returns:
        `SolidDesign` listo para simular con la curva de ese motor.
    """
    return replace(
        example.design,
        loaded_motor_mass_kg=motor.loaded_mass_g / 1000,
        burned_motor_mass_kg=motor.burned_mass_g / 1000,
        motor_length_m=motor.length_mm / 1000,
    )
