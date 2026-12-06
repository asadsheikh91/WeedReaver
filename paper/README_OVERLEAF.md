# Overleaf Two-Column LaTeX Package — *Beyond Flat Orthomosaic*

## Authors & Supervision
- **Authors:** Asad Amad (`22I-1329`), Saad Ahmed (`22I-1084`), Abdul Rafay Ashfaq (`22I-0954`)
- **Project Instructor & Research Supervisor:** Dr. Labiba Fahad
- **Institution:** Department of Computer Science, School of Computing, FAST-NUCES, Islamabad, Pakistan

## Files Included in `paper/`
- **`Beyond_Flat_Orthomosaic_Overleaf.zip`** — Ready-to-upload Overleaf project archive containing `main.tex`, `references.bib`, and all 6 publication-grade 300-DPI figures inside `figures/`.
- **`main.tex`** — Two-column `IEEEtran` LaTeX manuscript with full derivations, algorithms, tables, PGFPlots $d^4$ curve, and `\includegraphics` figures.
- **`references.bib`** — 38 verified peer-reviewed references across remote sensing, cuticular botany, fluid–structure *honami* mechanics, and computer vision.
- **`figures/`** — 6 external 300-DPI scientific figures:
  1. `fig_concept_sensing.png` — Dual-modality 10–15 m UAV acquisition schematic (Multi-Angle BRDF + Hover Vibrometry over *chatta* wheat with ArUco quadrats).
  2. `fig_real_ortho_bottleneck.png` — Real *WeedReaver* OpenDroneMap stitched orthomosaic, full-res zoom crop showing 2D stitching loss, and spot-spray prescription map.
  3. `fig_botanical_dichotomy.png` — Side-by-side botanical & optical comparison of *Triticum aestivum* ($\beta$-diketone wax tubules, $70^\circ$ leaves, auricles, $3.5\text{ mm}$ stem) vs. *Phalaris minor* ($40^\circ$ arching smooth cuticle, $2.2\text{ mm}$ stem, membranous ligule).
  4. `fig_goniometry_brdf.png` — Analytical hemispherical polar BRDF maps and principal-plane reflectance curves showing nadir collision vs. off-nadir divergence.
  5. `fig_vibrometry_spectra.png` — Rotor-wash decay ($<0.18\text{ m/s}$ at 10–15 m), Welch velocity PSD resonance separation, and $2\times 2\text{ m}$ *honami* phase-coherence map $\Phi(x,y)$.
  6. `fig_goniovibronet_arch.png` — *GonioVibroNet* three-stream physics-informed architecture with Solar-FiLM conditioning, Atmosphere Gate, and Dirichlet Evidential Abstention.

## How to Compile on Overleaf (Takes 10 Seconds)
### Option A — One-Click ZIP Upload (Recommended)
1. Go to [https://www.overleaf.com/project](https://www.overleaf.com/project).
2. Click **New Project** → **Upload Project** and select **`Beyond_Flat_Orthomosaic_Overleaf.zip`** from this `paper/` folder.
3. Click **Recompile** — Overleaf automatically unpacks `main.tex`, `references.bib`, and `figures/*.png` and builds the complete two-column IEEE PDF!

### Option B — Manual Upload into a Blank Project
1. On Overleaf, click **New Project** → **Blank Project**.
2. Upload **`main.tex`** and **`references.bib`** to the root of the project.
3. Create a folder named **`figures`** in Overleaf's left sidebar and upload all 6 `.png` files from `paper/figures/` into it, then click **Recompile**.
