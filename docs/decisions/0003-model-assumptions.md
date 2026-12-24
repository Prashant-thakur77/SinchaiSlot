# 0003 Modelling assumptions

The diesel flow, the groundwater cap and the village were replaced in 0011. The rest still holds.

Values with no published source are recorded in
`packages/schemas/sinchai_schemas/constants.yaml` with `kind: assumption` and a reason. The ones that
move the headline numbers (mill demand, mill price, battery packs, tariff) are swept in the
Prayogshala sensitivity analysis so the reader can see how much each matters.

Key choices:
- Pump: 5 HP (3.7 kW), 30 m3/h at 20 m head. 30 m3/h makes Rs 100/h solar water about Rs 3.3/m3,
  inside the Rs 3-4/m3 a per-m3 operator publishes, so the published prices stay mutually consistent.
- Diesel counterfactual: a 5 HP diesel pump at 1 L/h (ACIAR). Its flow is now 20 m3/h (0011), so diesel avoided =
  solar m3 / 20 litres.
- Soil: loam, 150 mm total available water per metre of root zone (FAO-56 table 19 mid-range).
- Paddy: 150 mm puddling, 3 mm/day percolation, 50 mm pond target, AWD trigger at 150 mm below surface.
- Annual cluster extraction cap 234 mm over the command area, from CGWB's district figures (0011); block Safe (CGWB 2025).
