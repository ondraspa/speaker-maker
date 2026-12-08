# Speaker Analyzer `SystemDesign` JSON Schema Reference

A `design.json` file defines a complete 1-to-4 way loudspeaker system:

```json
{
  "name": "Reference 2-Way Bookshelf",
  "input_voltage_v": 2.83,
  "input_power_w": 50.0,
  "baffle": {
    "width_mm": 220.0,
    "height_mm": 380.0,
    "depth_mm": 280.0,
    "wall_thickness_mm": 18.0,
    "edge_treatment": "roundover",
    "edge_radius_mm": 19.0
  },
  "drivers": [
    {
      "id": "woofer",
      "name": "6.5\" Midwoofer",
      "role": "woofer",
      "baffle_x_mm": 110.0,
      "baffle_y_mm": 165.0,
      "z_offset_mm": 14.0,
      "inverted_polarity": false,
      "ts": {
        "fs_hz": 38.0,
        "qts": 0.36,
        "qes": 0.40,
        "qms": 3.6,
        "vas_l": 24.0,
        "sd_cm2": 135.0,
        "xmax_mm": 6.5,
        "re_ohm": 6.2,
        "le_mh": 0.65,
        "bl_tm": 8.4,
        "mms_g": 17.5,
        "cms_mm_n": 1.00,
        "diameter_mm": 165.0,
        "cutout_mm": 145.0
      },
      "enclosure": {
        "topology": "vented",
        "vb_l": 16.0,
        "fb_hz": 42.0,
        "fill_factor": 1.08,
        "port_type": "circular",
        "port_diameter_mm": 50.0,
        "port_end_correction": 0.732
      },
      "crossover": {
        "mode": "passive",
        "filter_type": "lowpass",
        "alignment": "lr2",
        "fc_hz": 2200.0,
        "bsc_enabled": true,
        "bsc_r_ohm": 4.7,
        "bsc_l_mh": 1.8,
        "zobel_enabled": true
      }
    }
  ]
}
```

## `.FRD` and `.ZMA` Format Notes
- Standard 2- or 3-column ASCII text (`Frequency_Hz Magnitude_dB [Phase_deg]` for `.frd`, `Frequency_Hz Impedance_Ohm [Phase_deg]` for `.zma`).
- Mixed line endings (`CRLF`/`LF`), spaces, tabs, or commas are normalized automatically.
- Lines starting with `*`, `#`, `;`, or non-numeric headers are ignored.
- When phase is omitted, minimum phase is reconstructed via Hilbert transform.
