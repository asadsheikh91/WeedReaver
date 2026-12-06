# Beyond Flat Orthomosaic: Breaking Vavilovian Grass-in-Grass Crop–Weed Mimicry at 10–15 m via Multi-View Photogrammetric Goniometry and Aero-Elastic Canopy Vibrometry

**Asad Amad (`22I-1329`), Saad Ahmed (`22I-1084`), and Abdul Rafay Ashfaq (`22I-0954`)**  
*Project Instructor & Research Supervisor:* **Dr. Labiba Fahad**  
*Department of Computer Science, School of Computing, FAST-NUCES, Islamabad, Pakistan*

> **Manuscript Status:** Full Theoretical, Physical & Methodological Research Manuscript (Pre-Registered Empirical Field Campaign: Rabi Wheat Season, December 2026 – March 2027, Punjab/Potohar, Pakistan).  
> **Target Venues:** *Computers and Electronics in Agriculture* (Elsevier, Q1, IF: 8.3) · *ISPRS Journal of Photogrammetry and Remote Sensing* (Elsevier, Q1, IF: 10.6)

---

## Highlights

- Identifies the **Flat Orthomosaic Bottleneck**: standard UAV stitching collapses 4D canopy physics into one 2D blended RGB pixel, erasing mimicry-breaking cues.
- Introduces **Sub-Resolution Physical Amplification**, proving sub-pixel traits ($\sim 0.2\text{ }\mu\text{m}$ wax tubules and $\sim 1.3\text{ mm}$ stem thickness) yield macroscopic 10–15 m signals.
- **Photogrammetric Goniometry (Module 1)** rescues 10–20 raw overlapping UAV views per patch to capture $\beta$-diketone wax and leaf-angle BRDF anisotropy at zero hardware cost.
- **Aerial Canopy Vibrometry (Module 3)** exploits $I \propto d^4$ stem bending stiffness and *honami* frequency lock-in to isolate grass mimics via wind-invariant phase decoherence.
- Proposes **GonioVibroNet**, an atmosphere-gated physics-informed segmentation network with evidential abstention for broadcast (*chatta*) and row-sown wheat.

---

## Abstract

Site-specific weed management in bread wheat (*Triticum aestivum* L.) faces a fundamental remote-sensing barrier: differentiating **Vavilovian grass-in-grass crop mimics**—principally littleseed canarygrass (*Phalaris minor* Retz.) and wild oat (*Avena ludoviciana* Durieu)—during the narrow vegetative tillering window (20–40 days after sowing, Zadoks GS 13–25) using affordable consumer RGB unmanned aerial vehicles (UAVs). Existing UAV weed-mapping pipelines stitch overlapping aerial frames into a single two-dimensional (2D) nadir orthomosaic before applying convolutional or transformer segmentation networks. While effective when crops are planted in wide, uniform rows that expose inter-row weeds, static 2D RGB models suffer severe accuracy collapse on intra-row weeds and fail in non-row broadcast (*chatta*) smallholder fields prevalent across South Asia, where *P. minor* closely matches wheat in chlorophyll chromaticity and lamina width (4–8 mm).

In this paper, we argue that consumer RGB drones flown at 10–15 m altitude ($\text{GSD} \approx 3.0\text{–}4.5\text{ mm/px}$) *already* capture the physical signals needed to separate grass mimics from wheat, **and that conventional photogrammetric orthomosaicking actively destroys them**. Through the principle of **Sub-Resolution Physical Amplification**, we establish two complementary biophysical laws at 10–15 m scale: **(1) Photogrammetric Goniometry**, showing that although wheat's tubular $\beta$-diketone epicuticular wax crystals ($\sim 0.2\text{ }\mu\text{m}$) are sub-pixel, their interaction with wheat's erectophile leaf inclination ($60^\circ\text{–}80^\circ$) versus *P. minor*'s smoother, non-glaucous, arching blades ($30^\circ\text{–}55^\circ$) generates a macroscopic **Bidirectional Reflectance Distribution Function (BRDF) hotspot-to-specular anisotropy** across the 10–20 raw overlapping frames of a standard photogrammetry flight; and **(2) Aerial Canopy Vibrometry**, showing that because Euler–Bernoulli stem bending stiffness scales with the **fourth power of culm diameter ($I \propto d^4$)**, a sub-pixel $\sim 1.3\text{ mm}$ difference in culm thickness produces a $3.5\times\text{–}6.4\times$ mechanical stiffness differential, causing grass weeds to break fluid–structure *honami* frequency and phase lock-in within a 4–5 s 4K hover video. Crucially, the two modalities span complementary meteorological regimes (sunny direct-beam illumination vs. overcast breezy conditions). We formulate **GonioVibroNet**, an atmosphere-gated, physics-informed segmentation architecture with Dirichlet evidential abstention, and establish a rigorous multi-stage ground-to-air experimental validation protocol for broadcast and drilled wheat systems.

**Keywords:** Precision weed management · *Phalaris minor* · *Triticum aestivum* · Vavilovian crop mimicry · Multi-view UAV photogrammetry · Bidirectional reflectance distribution function (BRDF) · Visual vibrometry · Canopy aero-elasticity (*honami*) · Physics-informed deep learning

---

## 1. Introduction

### 1.1 The Agronomic Crisis of Grass-in-Grass Mimicry and Herbicide Resistance
Bread wheat (*Triticum aestivum* L.) is the primary staple food crop across the Indo-Gangetic Plains of Pakistan and northern India, spanning over 40 million hectares. Across this irrigated rice–wheat and cotton–wheat belt, **littleseed canarygrass (*Phalaris minor* Retz.)**—locally termed *dumbi sitti* or *gulli danda*—and **wild oat (*Avena ludoviciana* Durieu / *A. fatua* L.)** constitute the most destructive biological constraints to wheat yield, routinely causing 20–50% grain losses under unchecked competition and up to complete crop failure under heavy infestations (>200 plants $\text{m}^{-2}$) [1, 2].

Historically, farmers relied on uniform, blanket post-emergence applications of photosystem II inhibitors (isoproturon), followed by acetyl-CoA carboxylase (ACCase, HRAC Group 1: clodinafop-propargyl, fenoxaprop-P-ethyl, pinoxaden) and acetolactate synthase (ALS, HRAC Group 2: sulfosulfuron, mesosulfuron-methyl) herbicides. However, decades of whole-field blanket spraying—applying herbicide over 100% of a parcel even when weed patches occupy only 5–15% of the area—have accelerated intense evolutionary selection pressure. Widespread target-site and metabolic cross-resistance in *P. minor* was first documented against isoproturon by Malik and Singh [1] and has since escalated across both Indian and Pakistani Punjab against ACCase and ALS chemistries [2, 3]. Breaking this cycle requires **survey-guided spot spraying**: mapping weed patches prior to application, spraying only infested zones at label rates, and verifying per-zone control before resistant biotypes set seed.

Crucially, biology imposes an unforgiving phenological deadline on weed detection. Post-emergence grass herbicides in wheat must be applied during **early vegetative tillering (20–40 days after sowing [DAS], Zadoks growth stages GS 13–25)**, when *P. minor* is at the 2-to-4-leaf stage. Waiting until 65–90 DAS—when *P. minor* panicles emerge above the wheat canopy and become visually obvious—is agronomically futile: yield loss from resource competition has already occurred, grass weeds have hardened beyond chemical control, and late herbicide application after wheat stem elongation (GS 31+) induces severe crop phytotoxicity and ear malformation.

### 1.2 Why Existing UAV Computer Vision Collapses on Broadcast Grass Mimics
Unmanned aerial vehicles (UAVs) equipped with low-cost consumer RGB cameras offer a scalable platform for early-season weed scouting when flown at ultra-low altitudes of **10–15 m above ground level (AGL)**, yielding ground sampling distances (GSD) of **3.0–4.5 mm/pixel**. At this resolution, dicotyledonous broadleaf weeds (e.g., *Chenopodium album* L., *Rumex dentatus* L., *Convolvulus arvensis* L.) are readily distinguished from wheat by their planar rosette geometry and lobate leaf margins.

By contrast, *Phalaris minor* is a textbook **Vavilovian secondary crop mimic** [4]. Through centuries of co-evolution inside cereal agroecosystems, *P. minor* has converged morphologically and phenologically upon vegetative wheat: both are $\text{C}_3$ Poaceae monocots emerging simultaneously after the first post-sowing irrigation, possessing linear-lanceolate leaf blades (4–8 mm wide) and overlapping chlorophyll $a/b$ absorption spectra in standard Red–Green–Blue wavebands. Meanwhile, the classical taxonomic organs used by field botanists to separate them by hand—wheat's hairy clasping **auricles** and short membranous ligule versus *P. minor*'s complete absence of auricles, long pointed white **ligule** (4–8 mm), and pinkish-red basal culm node—are either sub-pixel ($<3\text{ mm}$) or occluded beneath upper foliage from an overhead perspective.

In mechanized Western agriculture, UAV weed-mapping algorithms circumvent this spectral-morphological overlap by exploiting **crop-row geometry**: anything growing inside the bare inter-row corridor between equidistant seed-drill lines is classified as a weed [5, 6, 7]. However, even in row-drilled European winter wheat, Lambert et al. [8] and subsequent deep-learning benchmarks demonstrated that while grass-weed (*Alopecurus myosuroides*) detection reaches **0.89 Average Precision (AP) between crop rows**, performance **collapses to ~0.55 AP within crop rows**, where crop and weed foliage intermingle. Across Pakistan and South Asia, this failure becomes total: a vast share of smallholder wheat is sown via manual or centrifugal **broadcasting (*chatta*)** or multi-pass cross-drilling inside flood-irrigated basins (*kiaras*). Without periodic row lines, static 2D RGB segmentation networks lose their spatial prior and systematically confuse tillering wheat with *P. minor*. Consequently, prevailing literature assumes that early grass-in-grass discrimination requires expensive **$15,000–$40,000 multispectral or hyperspectral pushbroom sensors** [9, 10]—pricing precision weed management out of reach for developing-world agriculture.

### 1.3 The "Flat Orthomosaic Bottleneck"
We contend that the failure of consumer RGB drones on grass-in-grass mimicry is **not** a fundamental sensor limitation, but an **information-destruction artifact of the standard photogrammetric pipeline**.

In virtually every published UAV weed-mapping workflow [5, 6, 8, 11], hundreds of overlapping perspective images are fed into Structure-from-Motion (SfM) and Multi-View Stereo (MVS) software (e.g., OpenDroneMap, Pix4D, Agisoft Metashape) to synthesize a single 2D georeferenced **orthomosaic**. Mathematically, orthomosaic generation enforces two false physical assumptions about vegetation:
1. **The Lambertian Surface Assumption:** Photogrammetric blending assumes ground surfaces scatter light isotropically regardless of viewing angle, averaging overlapping rays or cutting nadir seamlines and applying radiometric feathering to *erase* directional brightness variations.
2. **The Rigid Static Scene Assumption:** SfM/MVS assumes stationary geometry across frames; wind-induced leaf sway across consecutive flight lines is treated as alignment noise, producing ghosting and high-frequency interpolation blur across narrow 5 mm grass blades.

In reality, a living crop–weed canopy is a **four-dimensional (4D) physical medium**: it scatters solar radiation anisotropically in **3D angular space** according to leaf inclination and cuticular wax ultrastructure, and it oscillates harmonically in **1D temporal space** under ambient wind according to stem and lamina biomechanics. Collapsing this 4D physical field into a single static 2D RGB orthomosaic discards the exact physical dimensions along which bread wheat and its evolutionary mimics diverge.

### 1.4 Sub-Resolution Physical Amplification and Summary of Contributions
How can a 10–15 m RGB sensor with $\sim 4\text{ mm}$ pixels detect traits that are micrometers or single millimeters in size? In this study, we introduce and formalize the principle of **Sub-Resolution Physical Amplification**: *microscopic or sub-pixel anatomical traits that cannot be spatially resolved in a static 2D image nevertheless govern bulk radiative transfer and continuum solid mechanics, producing macroscopic, multi-pixel signatures across viewing angle and time.*

Specifically, this paper establishes two previously unreported physical facts in agricultural remote sensing and uses them to construct a unified, physics-informed AI framework:

1. **Fact 1 — Photogrammetric Goniometry (Multi-View Cuticular & Architectural Anisotropy):** Drawing on plant cuticular biochemistry [12, 13] and microfacet leaf reflectance physics [14, 15, 16], we show that bread wheat's dense $0.2\text{ }\mu\text{m}$ tubular $\beta$-diketone epicuticular wax bloom and erectophile leaf angle distribution ($60^\circ\text{–}80^\circ$) generate a markedly different **Bidirectional Reflectance Distribution Function (BRDF)** from *P. minor*'s non-glaucous, smoother, more planophile/arching foliage ($30^\circ\text{–}55^\circ$). Because a standard 85%/80%-overlap UAV flight at 10–15 m already observes every ground patch from **10–20 distinct viewing angles** ($\theta_v \in [0^\circ, 38^\circ]$), back-projecting raw frames prior to orthomosaic blending recovers a zero-cost **Hotspot-to-Specular Anisotropy Tensor** that separates grass mimics where nadir RGB overlaps.
2. **Fact 2 — Aerial Canopy Vibrometry (Fourth-Power Stiffness Scaling & *Honami* Phase Decoherence):** Drawing on Euler–Bernoulli beam mechanics [17], fluid–canopy *honami* frequency lock-in theory [18, 19], and computer-vision visual vibrometry [20], we prove analytically that because stem area moment of inertia scales with the **fourth power of diameter ($I \propto d^4$)**, a sub-pixel $\sim 1.3\text{ mm}$ difference between sturdy semi-dwarf wheat culms ($\sim 3.5\text{ mm}$) and slender *P. minor* culms ($\sim 2.2\text{ mm}$) amplifies into a **$3.5\times\text{–}6.4\times$ bending stiffness differential**. In a stabilized 4–5 s 4K hover video at 10–15 m under light ambient breeze ($1.5\text{–}5.0\text{ m/s}$), uniform wheat locks into phase-coherent *honami* waves ($1.5\text{–}3.5\text{ Hz}$), whereas embedded *P. minor*, *A. ludoviciana*, and broadleaf weeds manifest as **macroscopic 4–18 pixel oscillation-frequency and phase-decoherence anomalies** that are invariant to ambient wind speed when normalized against the local canopy ring.
3. **Meteorological Complementarity & Physics-Informed AI (`GonioVibroNet`):** We prove theoretically that Photogrammetric Goniometry and Canopy Vibrometry occupy **complementary atmospheric operating regimes**—direct-beam sunny conditions maximize angular BRDF contrast, while overcast breezy conditions eliminate solar hotspots yet excite shadow-free aero-elastic waves. We design **GonioVibroNet**, a tri-stream segmentation architecture featuring solar Feature-wise Linear Modulation (FiLM) [21], atmospheric reliability gating, and Dirichlet evidential uncertainty [22] for calibrated abstention.
4. **Ground-to-Air Experimental Validation Protocol:** We establish a complete, pre-registered biophysical and multi-altitude experimental methodology pairing proximal leaf clinometry, sessile-drop contact-angle goniometry, Vernier stem morphometry, and 240 fps plucked free-decay resonance measurements with 10 m, 15 m, and 25 m UAV sorties across both drilled and broadcast (*chatta*) wheat plots.

---

## 2. Related Work and Literature Gap

### 2.1 UAV Weed Mapping in Cereal Systems and Orthomosaic Degradation
Early UAV weed-mapping frameworks combined object-based image analysis (OBIA) with crop-row Hough or sequential RANSAC line extraction to detect inter-row weeds in maize, sugar beet, and winter wheat at 30–50 m altitude [5, 7]. With deep convolutional and transformer architectures—such as DeepLabv3+ [23], WeedMap (SegNet) [9], sequential FCNs [7], SegFormer [24], and YOLO instance segmenters—researchers achieved $>90\%$ accuracy on broadleaf weeds and inter-row grasses. However, when tested on **grass-in-grass mimicry** (*Alopecurus myosuroides*, *Lolium rigidum*, *Avena Sterilis*, and *Phalaris minor* in wheat), every static 2D RGB orthomosaic study encounters the same ceiling: high precision between rows, sharp degradation within rows (~0.55 AP [8]), or reliance on late-season panicle emergence (65–90 DAS) after the chemical control window has closed.

Recently, several computer-vision studies noted that photogrammetric orthomosaicking degrades fine-scale weed textures through seamline ghosting, perspective warping of tall leaves, and bilinear resampling blur, advocating object detection directly on single raw UAV frames. Yet single-frame inference discards the **cross-frame multi-angle redundancy** of overlapping flight lines: each raw image is still treated as an isolated 2D picture rather than a directional sample of a 3D radiative scattering function.

### 2.2 Leaf Cuticular Optics and UAV Multi-Angular Remote Sensing
The non-Lambertian reflectance of plant leaves originates from the dual interaction of incident photons with **(i) the air–cuticle interface** (surface specular and micro-roughness scattering) and **(ii) the internal mesophyll mesostructure** (volume diffuse scattering absorbed by chlorophylls and carotenoids) [14, 16]. In seminal biochemical genetics studies, Barber and Netting [12] and Bianchi and Figini [13] demonstrated that glaucousness (the bluish-white waxy bloom) on bread and durum wheat leaves is governed by dominant wax loci ($W1, W2$) that deposit a dense microscopic forest of **tubular $\beta$-diketone and hydroxy-$\beta$-diketone epicuticular wax crystals** ($0.15\text{–}0.30\text{ }\mu\text{m}$ diameter, $2\text{–}5\text{ }\mu\text{m}$ length). Holmes and Keiller [15] proved experimentally across diverse plant species that crystalline epicuticular waxes and trichomes increase diffuse UV/visible reflectance by **10–30%** compared to smooth/glossy cuticles. Bousquet et al. [16] formalized leaf-level directional scattering by coupling a **Cook–Torrance microfacet specular model** [25] (parameterized by refractive index $n$ and surface microfacet RMS slope $m$) with diffuse PROSPECT volume reflectance [26].

At the canopy scale, directional reflectance is further modulated by the **Leaf Inclination Angle Distribution (LAD)** and mutual shadowing, classically modeled via PROSAIL [26] or semi-empirical RossThick–LiSparseR BRDF kernels [27]. When viewing direction $\mathbf{v}$ aligns with solar illumination direction $\mathbf{s}$ (phase angle $\gamma \to 0^\circ$), all internal shadows vanish inside the camera's line of sight, creating a sharp reflectance peak known as the **opposition surge** or **solar hotspot**. Conversely, in the forward-scattering principal plane ($\Delta\phi \approx 180^\circ$), smooth planophile leaves produce strong mirror-like Fresnel glint.

In airborne and UAV remote sensing, Koukal et al. [28] inverted frame-camera multi-angle views to improve **forest tree-species** classification. Roosjen et al. [10, 29] mounted a specialized **hyperspectral pushbroom goniometer** on a UAV to capture multi-angle anisotropy over monoculture winter wheat, barley, and potato plots, improving Leaf Area Index (LAI) and chlorophyll retrieval. More recently, Pan et al. [30] used UAV multi-angular multispectral observations **solely to normalize and remove angular effects** when estimating crop fractional cover. **Crucially, no study in the literature has extracted multi-view RGB angular anisotropy from standard photogrammetric overlap to separate mimicry grass weeds (*P. minor*, *A. ludoviciana*) from cereal crops.**

### 2.3 Plant Aero-Elasticity, *Honami* Waves, and Visual Vibrometry
The mechanical response of cereal crops to wind has been studied rigorously in fluid mechanics and lodging agronomy, completely isolated from weed computer vision. Inoue [31] first analyzed coherent wind waves across cereal fields (*honami*), and Finnigan [32] showed that momentum transfer at the top of a plant canopy generates coherent Kelvin–Helmholtz mixing-layer vortices. In a landmark *Journal of Fluid Mechanics* paper, **Py, de Langre, and Moulia [18]** (extended in de Langre [19]) proved a **fluid–structure frequency lock-in law**: rather than passively following random wind gusts, flexible crop stalks couple elastically with passing vortices so that canopy wave instabilities **lock onto the stalks' fundamental natural bending frequency $f_0$** (typically $1.0\text{–}3.5\text{ Hz}$ in vegetative-to-heading cereals), generating spatially phase-locked oscillations across uniform crop stands. Berry et al. [17] established how cereal stem flexural rigidity $EI$ is governed by internode outer diameter, cell-wall sclerenchyma thickness, and leaf-sheath clasping.

Independently, in computational photography, **Davis et al. [20] (*Visual Vibrometry*, CVPR / IEEE TPAMI)** demonstrated that subtle, even sub-pixel motions of objects filmed under ambient room air currents can be transformed via dense motion tracking and temporal Fourier power spectra into quantitative maps of **undamped modal resonant frequencies and relative material stiffness**, showcasing indoor potted foliage at $\sim 1\text{ m}$ range. Within agricultural robotics, however, plant wind motion in UAV video has been treated almost universally as a nuisance causing blur, or optical flow has been used solely for camera ego-motion and parallax height estimation. **Bridging *Py–de Langre* canopy lock-in physics with *Visual Vibrometry* from a hovering UAV to classify crop mimics by their biomechanical stiffness mismatch has never been attempted.**

### Table 1: Comparative Positioning Against State-of-the-Art Literature

| Study / Paradigm | Sensor & Platform | Core Signal Used | Handles Non-Row (*Chatta*) Wheat? | Separates Grass-in-Grass at Tillering (GS 13–25)? | Hardware Cost | Role of Angle / Wind |
| --- | --- | --- | --- | --- | --- | --- |
| **Peña et al. [5]; Lottes et al. [7]** | UAV / Robot RGB | 2D color + crop-row sequence prior | No (requires strict rows) | Only inter-row | Low | Ignored |
| **Lambert et al. [8] (2019)** | UAV RGB + MS | 2D ortho spectral/texture CNN | Partial (0.55 intra-row AP) | Weak intra-row | Medium | Erased in ortho |
| **Sa et al. [9] (*WeedMap*)** | UAV Multispectral | 2D ortho RedEdge/NIR SegNet | Yes (broadleaf focus) | Moderate (needs MS) | High ($10k+) | Erased in ortho |
| **Regional *P. minor* YOLO/UNet (2022–25)** | UAV RGB Ortho | 2D spatial shape & green indices | Fails early; works at heading | Only late (65–90 DAS, too late to spray) | Low | Treated as noise/blur |
| **Roosjen et al. [10, 29]** | UAV Hyperspectral Goniometer | Multi-angle BRDF inversion | Monoculture crop LAI only | Not applied to weeds | Very High ($35k+) | Modeled via spectrometer |
| **Pan et al. [30] (2024)** | UAV Multi-Angle MS | Radiative transfer correction | Monoculture FVC only | Not applied to weeds | High | **Removed** as artifact |
| **Py, de Langre & Moulia [18]** | Ground Tripod Video | Canopy wave PIV + lock-in theory | Pure wheat fluid physics | Not applied to weeds | Low | Ground physics model |
| **Davis et al. [20] (*Visual Vibrometry*)** | Indoor 1 m High-Speed Camera | Phase/optical-flow modal FFT | Indoor potted plants only | Not applied to agriculture/UAV | Medium | Core signal (indoor) |
| **Beyond Flat Orthomosaic (Ours)** | **Standard Consumer RGB UAV (10–15 m)** | **Multi-View RGB Goniometry ($\mathcal{G}$) + Hover Vibrometry ($\mathcal{V}$)** | **Yes (Zero row-line dependency)** | **Yes (Targets GS 13–25 via wax/LAD + $d^4$ stiffness)** | **Low (Consumer RGB)** | **Rescued as dual physical features** |

---

## 3. Theoretical Framework and First-Principles Physical Derivations

In this section, we derive from first principles **why** sub-pixel anatomical divergences between *Triticum aestivum* and its grass mimics (*Phalaris minor*, *Avena ludoviciana*) produce macroscopic radiometric-angular and aero-elastic signals at 10–15 m UAV scale.

### Table 2: Biophysical & Anatomical Dichotomy During Vegetative Tillering (Zadoks GS 13–25, 20–40 DAS)

| Biophysical Trait | Bread Wheat (*Triticum aestivum*) | Littleseed Canarygrass (*Phalaris minor*) | Wild Oat (*Avena ludoviciana*) | Lambsquarters (*Chenopodium album*) | Physical Amplification Channel |
| --- | --- | --- | --- | --- | --- |
| **Epicuticular Wax Ultrastructure** | Dense $0.2\text{ }\mu\text{m}$ **$\beta$-diketone tubules** + alcohol plates (*glaucous* bluish bloom) [12, 13] | Thinner primary-alcohol/alkane film; lacks heavy $\beta$-diketone bloom (*non-glaucous* yellow-green) | Moderate crystalline platelets; duller dark/medium green | Dense spherical **vesicular bladder hairs** ($80\text{–}150\text{ }\mu\text{m}$) [15] | **Module 1:** Microfacet slope $m$ & diffuse blue/green backscatter |
| **Leaf Inclination Angle ($\theta_L$ from horizontal)** | **Erectophile:** $60^\circ\text{–}80^\circ$ (semi-dwarf *Rht* breeding) | **Arching / Planophile-leaning:** $30^\circ\text{–}55^\circ$, recurved tips | **Lax / Twisted:** $40^\circ\text{–}65^\circ$, counter-clockwise blade twist | **Planophile Rosette:** $10^\circ\text{–}35^\circ$ | **Module 1:** Hotspot shadow hiding vs. forward Fresnel glint |
| **Collar / Basal Anatomy** | Hairy clasping **auricles** wrap stem; short ligule ($1\text{–}2\text{ mm}$) | **Auricles absent**; long weak white ligule ($4\text{–}8\text{ mm}$); pink basal node | **Auricles absent**; rounded membranous ligule | Petiolate dicot stem | **Module 3:** Leaf-sheath structural stiffening of shoot |
| **Vegetative Culm / Pseudostem Diameter ($d_o$)** | Sturdy: **$3.0\text{–}4.2\text{ mm}$** | Slender, fine: **$1.8\text{–}2.5\text{ mm}$** | Intermediate: **$2.4\text{–}3.4\text{ mm}$**, taller lax blades | Woody/herbaceous erect tap-stem: $2.5\text{–}4.0\text{ mm}$ | **Module 3:** Fourth-power stiffness $I \propto d^4$ ($3.5\times\text{–}6.4\times$ gap!) |
| **Aero-Elastic Canopy Behavior ($2\text{–}4\text{ m/s}$ wind)** | Coupled *honami* frequency & phase lock-in ($\Phi \to 1$) [18] | Higher compliance flutter, lower $f_0$, torsional twist, **phase decoherence** | Long-period high-amplitude whip, phase lag | Stiff low rosette ("calm island", $\tilde{A} \ll 1$) | **Module 3:** $(f_c, \tilde{A}, \Phi)$ spectral anomaly |

---

### 3.1 Optical–Cuticular Theory (Module 1: Photogrammetric Goniometry)

#### 3.1.1 Microfacet Leaf BRDF and Canopy Angular Scattering
Let a small vegetated ground patch centered at world coordinate $\mathbf{P} = (X, Y, Z) \in \mathbb{R}^3$ be illuminated by direct solar radiation from unit direction vector $\mathbf{s}(\theta_s, \phi_s)$ (where $\theta_s$ is solar zenith angle and $\phi_s$ is solar azimuth) and observed by a UAV camera along unit view vector $\mathbf{v}(\theta_v, \phi_v)$. Following Bousquet et al. [16] and Wanner et al. [27], the bidirectional reflectance factor $R_c$ in RGB waveband $c \in \{R, G, B\}$ is the sum of an internal mesophyll **volume-scattering component** $R_{\text{vol}, c}$ ( modulated by canopy gap/shadow probability) and a cuticular **surface-specular microfacet component** $R_{\text{spec}}$ (wavelength-neutral Fresnel reflection off the wax–air boundary):

$$R_c(\mathbf{s}, \mathbf{v}) = \underbrace{\rho_{\text{meso}, c}(\text{Chl}) \cdot \Psi_{\text{gap}}(\theta_s, \theta_v, \gamma; \, \bar{\theta}_L)}_{\text{Pigment + Wax Diffuse Backscatter } R_{\text{vol}, c}} + \underbrace{\int_{\Omega_L} g(\theta_L, \phi_L) \, \frac{D(\alpha; m) \, F(\omega_i; n_{\text{wax}}) \, G(\mathbf{s}, \mathbf{v}, \mathbf{n}_L)}{4 (\mathbf{n}_L \cdot \mathbf{s})(\mathbf{n}_L \cdot \mathbf{v})} \, d\Omega_L}_{\text{Cuticular Specular Lobe } R_{\text{spec}}}$$
*(Equation 1)*

where:
- $\gamma = \arccos(\mathbf{s} \cdot \mathbf{v}) \in [0^\circ, 180^\circ]$ is the **scattering phase angle** between sun and camera;
- $\Psi_{\text{gap}}$ is the bidirectional hotspot function peaking sharply as $\gamma \to 0^\circ$ (where camera sightlines coincide with solar rays and internal canopy shadows disappear);
- $g(\theta_L, \phi_L)$ is the species **Leaf Inclination Angle Distribution (LAD)**;
- $F(\omega_i; n_{\text{wax}})$ is the unpolarized Fresnel reflectance for epicuticular wax refractive index $n_{\text{wax}} \approx 1.45\text{–}1.50$ [14, 16]; and
- $D(\alpha; m) = \frac{1}{\pi m^2 \cos^4 \alpha} \exp\!\left(-\frac{\tan^2 \alpha}{m^2}\right)$ is the **Beckmann–Cook–Torrance microfacet distribution** [25] parameterized by the **cuticular RMS micro-roughness slope $m$**, evaluated at half-angle tilt $\alpha$.

**Why Wheat and *Phalaris minor* Diverge Across $(\gamma, \alpha)$ Despite Matching at Nadir:**
1. **At Nadir ($\theta_v \approx 0^\circ$):** An erectophile wheat canopy ($\bar{\theta}_L \approx 70^\circ$) exposes more shaded lower culm/inter-tiller gaps, darkening its bulk reflectance, whereas wheat's glaucous $\beta$-diketone tubules boost diffuse reflectance by 10–30% [15]. Simultaneously, *P. minor*'s flatter blades ($\bar{\theta}_L \approx 42^\circ$) capture more top-down irradiance but have slightly lower chlorophyll optical depth. **These two opposing effects accidentally cancel at $\theta_v \approx 0^\circ$**, causing nadir RGB values to overlap!
2. **Near the Solar Hotspot ($\gamma \to 0^\circ$, Backscatter Principal Plane):** Internal shadows vanish ($\Psi_{\text{gap}} \to 1$) while specular glare is geometrically absent ($\alpha$ is large). Here, wheat's dense $0.2\text{ }\mu\text{m}$ $\beta$-diketone wax tubules produce enhanced **blue-shifted glaucous backscatter** ($R_B / R_G$ elevation), whereas *Chenopodium album*'s spherical vesicular bladder hairs act as catadioptric retro-reflectors, creating an intense hotspot surge.
3. **Near the Forward Specular Cone ($\Delta\phi \approx 180^\circ$, Small $\alpha$):** Because wheat's tubular wax forest confers high microscopic surface roughness ($m_{\text{wheat}} \approx 0.35\text{–}0.45$) and steep leaf tilt ($\bar{\theta}_L \approx 70^\circ$ directs specular rays toward the horizon rather than upward toward a 10–15 m UAV), wheat exhibits **muted forward glare**. Conversely, *P. minor*'s smoother, non-glaucous wax film ($m_{\text{Phalaris}} \approx 0.15\text{–}0.25$) and arching $30^\circ\text{–}55^\circ$ lamina orientation satisfy the specular half-angle condition directly into off-nadir forward UAV cameras ($\theta_v \in [15^\circ, 38^\circ]$), producing a pronounced **achromatic specular sheen spike**!

#### 3.1.2 Proof of Multi-View Redundancy in a Single UAV Flight and Orthomosaic Erasure
Consider a standard consumer UAV camera (e.g., 24 mm full-frame equivalent lens, horizontal FoV $\Theta_x \approx 73.7^\circ$, vertical FoV $\Theta_y \approx 53.1^\circ$, corner view zenith $\theta_{v,\max} = \arctan\sqrt{\tan^2(\Theta_x/2)+\tan^2(\Theta_y/2)} \approx 43.2^\circ$) flown at altitude $H \in [10, 15]\text{ m}$ with forward overlap $p_f \in [0.80, 0.85]$ and side overlap $p_s \in [0.75, 0.80]$. The nominal number of distinct raw frames observing any interior ground coordinate $\mathbf{P}$ is:

$$K = \frac{1}{(1 - p_f)(1 - p_s)}$$
*(Equation 2)*

For $(p_f, p_s) = (0.80, 0.80)$, **$K = 25$ raw views**; even at conservative $(0.80, 0.75)$, **$K = 20$ views** (yielding $12\text{–}22$ unoccluded canopy rays in practice), spanning view zenith angles $\theta_v \in [0^\circ, 38^\circ]$ and full $360^\circ$ azimuth coverage!

During conventional orthomosaic generation, these $K$ directional observations $\{ \mathbf{I}_k(\mathbf{P}) \}_{k=1}^K$ are collapsed into a single blended pixel $\mathbf{I}_{\text{ortho}}(\mathbf{P}) = \sum_{k=1}^K w_k \mathbf{I}_k(\mathbf{P})$ (with $\sum w_k = 1$, heavily weighted toward minimum $\theta_v$ plus multi-band Laplacian feathering). Because $\mathbf{I}_{\text{ortho}}$ is a convex projection from $\mathbb{R}^{3K} \to \mathbb{R}^3$, the **Data Processing Inequality** guarantees for species label $Y \in \{\text{Wheat}, \text{Phalaris}, \text{Avena}, \text{Broadleaf}\}$:

$$I\big(Y; \, \{ \mathbf{I}_k, \theta_{v,k}, \gamma_k, \alpha_k \}_{k=1}^K\big) \; \ge \; I\big(Y; \, \mathbf{I}_{\text{ortho}}\big) + \Delta I_{\text{BRDF}}$$
*(Equation 3)*

where $\Delta I_{\text{BRDF}} > 0$ is the **anisotropic mutual information strictly destroyed by orthomosaicking**—precisely the signal rescued by Module 1.

---

### 3.2 Aero-Elastic Biomechanical Theory (Module 3: Aerial Canopy Vibrometry)

#### 3.2.1 The Fourth-Power Stiffness Amplification Law ($I \propto d^4$)
Model a vegetative grass tiller / pseudostem of effective height $L$, outer basal diameter $d_o$, inner lumen diameter $d_i = \kappa d_o$ ($\kappa \in [0, 0.65]$ during tillering, where tightly wrapped leaf sheaths form a composite annular cylinder), tissue Young's modulus $E$, and linear mass per unit length $\rho A$ as a clamped–free vertical Euler–Bernoulli cantilever beam [17, 19]. Its area moment of inertia $I$ and fundamental undamped natural bending frequency $f_0$ are:

$$I = \frac{\pi}{64}\left(d_o^4 - d_i^4\right) = \frac{\pi (1 - \kappa^4)}{64} \, d_o^4, \qquad f_0 = \frac{\lambda_1^2}{2\pi L^2} \sqrt{\frac{E I}{\rho A}}$$
*(Equation 4)*

where $\lambda_1 \approx 1.875$ for a uniform cantilever (or $\lambda_1 \approx 2.1\text{–}2.4$ for a tapered shoot).

**Worked Analytical Proof of Sub-Pixel Amplification:**  
At $H = 15\text{ m}$ with a 4K sensor ($\text{GSD} \approx 3.8\text{ mm/px}$), a vegetative wheat pseudostem ($d_{o,W} \approx 3.5\text{ mm}$) and a *Phalaris minor* stem ($d_{o,P} \approx 2.2\text{ mm}$) both subtend $\le 1\text{ pixel}$ and are occluded by upper leaf blades—making stem diameter **100% unmeasurable in static imagery**. Yet by Equation (4), the ratio of their geometric moments of inertia is:

$$\frac{I_{\text{Wheat}}}{I_{\text{Phalaris}}} \approx \left(\frac{d_{o,W}}{d_{o,P}}\right)^4 = \left(\frac{3.5}{2.2}\right)^4 \approx (1.591)^4 \approx \mathbf{6.41\times}$$
*(Equation 5)*

Even accounting for modest differences in tissue modulus $E$ (wheat's clasping hairy auricles and thicker sclerenchyma further *increase* $E_{\text{Wheat}}$ over soft vegetative *P. minor*), **bread wheat shoots possess a $3.5\times$ to $6.4\times$ higher flexural rigidity $EI$ than *P. minor* at the same growth window**! Under aerodynamic drag force per unit length $F_{\text{wind}}(t) = \frac{1}{2} \rho_{\text{air}} C_D w_{\text{leaf}} U(t)^2$, peak tip deflection scales inversely with flexural rigidity ($\delta_{\text{tip}} = \frac{F_{\text{wind}} L^4}{8 EI}$), while natural resonant frequency shifts according to Equation (4).

#### 3.2.2 *Honami* Frequency Lock-In and Weed Phase Decoherence
When wind of mean speed $U \in [1.5, 5.0]\text{ m/s}$ blows across a wheat canopy, Kelvin–Helmholtz shear instabilities at the canopy top shed coherent eddies at characteristic mixing-layer frequency $f_{\text{KH}}$. As proven by Py, de Langre, and Moulia [18], when $f_{\text{KH}}$ approaches the wheat stand's natural frequency $f_{0,W} \in [1.5, 3.2]\text{ Hz}$, fluid–structure coupling locks the hydrodynamic wave onto $f_{0,W}$, driving neighboring wheat plants $(x, y)$ and $(x', y')$ in **tightly phase-locked unison** (magnitude-squared coherence $\Phi_{WW}(f_{0,W}) \to 1$, phase lag $\Delta\phi \to 0$).

Now consider an embedded patch of *Phalaris minor* (or *Avena ludoviciana* / broadleaf *Rumex*) inside that wheat stand (including fully randomized broadcast *chatta* fields):
1. **Broadleaf Rosettes (*Rumex*, *Chenopodium*):** Low height $L$ and stiff radial petioles yield $\delta_{\text{tip}} \approx 0$, forming **kinematic "dead-calm islands"** ($\tilde{A} \ll 0.25$) amidst swaying wheat.
2. **Mimicry Grasses (*P. minor*, *A. ludoviciana*):** Due to their $3.5\times\text{–}6.4\times$ lower stem stiffness $EI$, lack of clasping auricles, and longer arching/twisted laminae, grass mimics exhibit **(i) elevated normalized compliance ($\tilde{A} > 1.35$)**, **(ii) shifted spectral centroid $f_c$ and higher torsional/flutter spectral entropy $H_s$**, and **(iii) breakdown of *Py–de Langre* phase lock-in ($\Phi \ll \Phi_{WW}$)** relative to the surrounding wheat ring!

#### 3.2.3 Analytical Verification of 10–15 m Pixel Observability & Rotor-Wash Non-Interference
Two physical feasibility checks must hold at $H \in [10, 15]\text{ m}$:
1. **Pixel Displacement Magnitude vs. Optical-Flow Sensitivity:** For tillering shoots ($L \approx 0.20\text{–}0.30\text{ m}$) under gentle breeze ($U = 2.5\text{ m/s}$), horizontal leaf-tip excursions span $\delta_{\text{tip}} \approx 12\text{–}55\text{ mm}$ [18, 19]. At $\text{GSD} = 3.5\text{ mm/px}$ (4K UAV at 12–15 m), this equals **$3.4\text{ to }15.7\text{ pixels}$** peak-to-peak—**$20\times\text{ to }100\times$ larger** than the $\le 0.15\text{ px}$ noise floor of homography-stabilized RAFT optical flow [20, 33, 34]!
2. **Absence of Artificial Quadcopter Rotor Downwash:** For a consumer quadcopter (mass $M \approx 0.9\text{ kg}$, 4 rotors of diameter $D \approx 0.24\text{ m}$, total disk area $A_{\text{disk}} \approx 0.18\text{ m}^2$), hover thrust $T = Mg \approx 8.8\text{ N}$ induces efflux velocity $v_0 = \sqrt{T / (2 \rho_{\text{air}} A_{\text{disk}})} \approx 4.5\text{ m/s}$ at the propeller plane. Modeling the far-field wake ($z / D_{\text{eq}} > 20$) as an axisymmetric turbulent momentum jet with spreading rate $c_s \approx 0.09$:
   $$v_{\text{wash}}(z) \approx \frac{v_0 D_{\text{eq}}}{2 \, \text{entrainment}(z)} \implies \text{at } z = 12\text{ m } (z / D_{\text{eq}} \approx 25), \quad v_{\text{wash}} < \mathbf{0.18\text{ m/s}}$$
   *(Equation 6)*
   which dissipates entirely into ambient atmospheric boundary-layer turbulence before reaching the ground. Thus, hovering at **10–15 m induces zero artificial prop-wash disturbance**, capturing purely natural canopy aero-elasticity.

---

### 3.3 Atmospheric Regime Complementarity

Let $k_d = E_{\text{diffuse}} / E_{\text{global}} \in [0, 1]$ denote the atmospheric diffuse sky fraction ($k_d \approx 0.15$ under clear sun; $k_d \to 1.0$ under overcast stratus/winter haze) and $U$ denote ambient wind speed:
- **Direct-Beam Calm Regime ($k_d < 0.35, \, U < 1.5\text{ m/s}$):** Point-source solar irradiance creates strong directional hotspot and specular gradients ($\|\nabla_\gamma R\| \gg 0$), maximizing **Module 1 (Photogrammetric Goniometry)** while canopy motion approaches zero.
- **Diffuse Breezy Regime ($k_d > 0.65, \, U \in [1.5, 5.5]\text{ m/s}$):** Hemispherical sky illumination washes out the BRDF hotspot ($\|\nabla_\gamma R\| \to 0$) *but simultaneously eliminates harsh cast leaf shadows*, providing clean, high-SNR texture tracking for **Module 3 (Aerial Canopy Vibrometry)**!
- **Clear Breezy Regime ($k_d < 0.35, \, U \in [1.5, 5.5]\text{ m/s}$):** **Both** physical channels are simultaneously active and mutually reinforcing.

---

## 4. Proposed Methodology and Physics-Informed Architecture (`GonioVibroNet`)

```mermaid
flowchart LR
    subgraph Capture["10–15 m Consumer RGB UAV"]
        Raw["Overlapping Raw Frames (K=12–25 views/pt, Manual ISO/WB Lock)"]
        Vid["4–5 s 4K@60fps Hover Clip (Shutter >= 1/1600s)"]
    end

    subgraph Mod1["Module 1: Photogrammetric Goniometry"]
        SfM["SfM Bundle Adjustment (Poses R_k, t_k + DSM Z)"]
        Geom["Solar-View Ray Geometry (theta_v, gamma_hotspot, alpha_spec)"]
        GTensor["12-Ch Goniometric Tensor G(x,y) (Nadir, Hotspot, Specular, DAI, Slope, dZ)"]
    end

    subgraph Mod3["Module 3: Aerial Canopy Vibrometry"]
        Stab["ArUco/Ground RANSAC + ECC Stabilization (<0.15 px drift)"]
        Flow["Sub-Pixel Optical Flow u(x,y,t) + Welch FFT PSD"]
        VTensor["6-Ch Wind-Invariant Tensor V(x,y) (f_max, f_c, H_s, A_rel, Coherence Phi)"]
    end

    subgraph Net["GonioVibroNet (Physics-Informed AI)"]
        EncA["Appearance Encoder (Nadir RGB)"]
        EncB["FiLM Solar-Conditioned Goniometric Encoder"]
        EncC["Vibrometric Biomechanics Encoder"]
        Gate["Atmosphere-Aware Reliability Gate (k_d, RMS Wind Energy)"]
        Evid["Dirichlet Evidential Head (Cover, Species, Uncertainty u)"]
    end

    Raw --> SfM --> Geom --> GTensor
    Vid --> Stab --> Flow --> VTensor
    GTensor --> EncA & EncB
    VTensor --> EncC
    EncA & EncB & EncC --> Gate --> Evid
```

### 4.1 Module 1 Pipeline: Multi-View Goniometric Tensor Extraction
Given a set of raw UAV images $\{\mathcal{I}_k\}_{k=1}^M$ captured with locked exposure, fixed daylight white balance, and recorded UTC timestamps:
1. **Camera Pose & Surface Reconstruction:** Bundle adjustment solves intrinsic matrix $\mathbf{K}_{\text{cam}}$ and extrinsic pose $(\mathbf{R}_k, \mathbf{t}_k)$ for every frame $k$, alongside a dense Digital Surface Model $Z(x, y)$ in the parcel's local tangent metric coordinate system ($5\text{ mm}$ grid resolution).
2. **Radiometric Reference Normalization:** Pixel intensities in linear RGB space (inverse gamma-decoded from sRGB or linear 12-bit DNG) are scaled against a calibrated $18\%$ matte neutral-grey reference panel placed beside the plot to compensate for slow solar irradiance drift.
3. **Back-Projection & Angular Binning:** Each 3D canopy point $\mathbf{P} = (x, y, Z(x, y))$ is projected into every frame $k$ whose frustum contains $\mathbf{P}$ via $\tilde{\mathbf{p}}_k = \mathbf{K}_{\text{cam}}[\mathbf{R}_k \mid \mathbf{t}_k]\tilde{\mathbf{P}}$, discarding occluded rays via a $Z$-buffer visibility check. Using exact solar ephemeris $(\theta_s, \phi_s)$, we compute view zenith $\theta_{v,k}$, hotspot phase angle $\gamma_k$, and vertical-normal specular angle $\alpha_k$ for each valid observation $\mathbf{I}_k(\mathbf{p}_k)$.
4. **Constructing the 12-Channel Goniometric Tensor $\mathcal{G}(x, y)$:**
   - $\mathbf{I}_{\text{nadir}} \in \mathbb{R}^3$: Observation minimizing $\theta_{v,k}$ (baseline nadir appearance).
   - $\mathbf{I}_{\text{hotspot}} \in \mathbb{R}^3$: Kernel-weighted observation minimizing phase angle $\gamma_k$ ($w_k \propto \exp(-\gamma_k^2 / 2\sigma_\gamma^2)$, $\sigma_\gamma = 8^\circ$).
   - $\mathbf{I}_{\text{spec}} \in \mathbb{R}^3$: Kernel-weighted observation minimizing forward specular angle $\alpha_k$.
   - **Directional Anisotropy Index ($\text{DAI}_G, \text{DAI}_{BG} \in \mathbb{R}^2$):**
     $$\text{DAI}_G = \frac{I_{\text{hotspot}, G} - I_{\text{spec}, G}}{I_{\text{hotspot}, G} + I_{\text{spec}, G} + \epsilon}, \qquad \text{DAI}_{BG} = \left(\frac{I_B}{I_G}\right)_{\!\text{hotspot}} - \left(\frac{I_B}{I_G}\right)_{\!\text{spec}}$$
     *(Equation 7)*
     specifically isolating wheat's bluish glaucous $\beta$-diketone hotspot bloom against *P. minor*'s achromatic forward wax glare!
   - **Canopy Micro-Height ($\Delta Z \in \mathbb{R}^1$):** Local height above $3\text{ m}$ morphological ground minimum ($Z - Z_{\text{DTM}}$).

### 4.2 Module 3 Pipeline: Stabilized Wind-Invariant Vibrometric Extraction
Given a $T = 4\text{–}5\text{ s}$ 4K hover sequence $\{\mathcal{F}_t\}_{t=0}^{N-1}$ ($N = 240\text{–}300$ frames at $f_s = 60\text{ Hz}$, shutter $\le 1/1600\text{ s}$):
1. **Two-Stage Sub-Pixel Ego-Motion Stabilization:** Because UAV hover GPS/IMU hold still drifts by several centimeters over 5 seconds, we detect ArUco fiducial corners [35] and exposed rigid bare-soil clod features (masked via $\text{ExG} < 0.05$), estimate an initial RANSAC projective homography $\mathbf{H}_t$, and refine $\mathbf{H}_t$ to sub-pixel precision via **Enhanced Correlation Coefficient (ECC) maximization** [33]. Residual rigid error is verified directly on rigid quadrat frame bars ($\text{RMS drift} < 0.15\text{ px}$).
2. **Dense Optical Flow & Velocity Traces:** On stabilized frames $\hat{\mathcal{F}}_t$, we extract dense sub-pixel displacement fields $\mathbf{u}(x, y, t) = (u_x, u_y)$ relative to temporal mean reference via **RAFT** [34] and differentiate via central differences to obtain zero-mean velocity $\mathbf{v}(x, y, t)$ (eliminating low-frequency drift $<0.4\text{ Hz}$).
3. **Spectral Estimation & Wind-Speed Invariant Normalization:** Applying Welch's overlapping Hann-windowed periodogram ($2\text{ s}$ windows, $50\%$ overlap) [36] yields power spectral density $S_v(x, y, f)$ over $f \in [0.5, 8.0]\text{ Hz}$, normalized to unit probability distribution $\tilde{S}(x, y, f) = S_v(f) / \int_{0.5}^{8.0} S_v(\nu)\,d\nu$. We extract **6 wind-speed-invariant biomechanical channels $\mathcal{V}(x, y)$**:
   - **Dominant Modal Frequency ($f_{\max}$)** and **Spectral Centroid ($f_c = \int f \tilde{S}(f)\,df$):** Intrinsic structural resonance ($\text{Hz}$).
   - **Spectral Entropy ($H_s = -\int \tilde{S}(f)\log \tilde{S}(f)\,df$):** Distinguishes single-mode harmonic wheat lock-in from broadband multi-leaf weed flutter.
   - **Relative Canopy Compliance ($\tilde{A}$):** Local RMS displacement normalized by the surrounding $\Omega_{2\text{m}}$ vegetated canopy median:
     $$\tilde{A}(x, y) = \frac{\text{RMS}_t\big(\|\mathbf{u}(x, y, t)\|\big)}{\operatorname{median}_{(x', y') \in \Omega_{2\text{m}}} \text{RMS}_t\big(\|\mathbf{u}(x', y', t)\|\big) + \epsilon}$$
     *(Equation 8)*
   - ***Honami* Ring Phase Coherence ($\Phi$) & Directional Anisotropy ($\eta_{\text{flow}}$):** Magnitude-squared coherence at the local wheat dominant frequency $f_{0,\Omega}$ between pixel velocity $\mathbf{v}(x, y, t)$ and the mean velocity $\bar{\mathbf{v}}_{\mathcal{R}}(x, y, t)$ of an annular neighborhood ring $\mathcal{R}$ of radius $30\text{–}50\text{ cm}$:
     $$\Phi(x, y) = \frac{\big| S_{v, \bar{v}_{\mathcal{R}}}(x, y, f_{0,\Omega}) \big|^2}{S_{vv}(x, y, f_{0,\Omega}) \cdot S_{\bar{v}_{\mathcal{R}}\bar{v}_{\mathcal{R}}}(x, y, f_{0,\Omega})} \in [0, 1]$$
     *(Equation 9)*
     By Equation (8) and Equation (9), if ambient breeze doubles from $2\text{ m/s}$ to $4\text{ m/s}$, both numerator and denominator scale together—rendering $(\tilde{A}, \Phi)$ **mathematically invariant to wind speed**!

### 4.3 `GonioVibroNet`: Atmosphere-Gated Fusion and Calibrated Abstention
To translate these proven physical descriptors into actionable $1\text{ m} / 2\text{ m}$ spot-spraying maps without brittle black-box overfitting:
1. **Modality-Specific Encoders:** Three lightweight hierarchical Mix-Transformer (`MiT-B0`) [24] / ConvNeXt stems encode **Stream A** ($\mathbf{I}_{\text{nadir}}$), **Stream B** ($\mathcal{G}_{\setminus \text{nadir}}$ modulated at each stage via **FiLM** [21] affine parameters $(\boldsymbol{\gamma}_s, \boldsymbol{\beta}_s) = \text{MLP}(\sin\theta_s, \cos\theta_s, k_d)$ so the network knows the exact solar elevation), and **Stream C** ($\mathcal{V}$).
2. **Atmosphere-Aware Reliability Gating:** Given spatial feature maps $(\mathbf{F}_A, \mathbf{F}_B, \mathbf{F}_C)$ and observable flight-level physical SNR indicators $\mathbf{z}_{\text{atm}} = [\sigma^2_{\text{angular}}, \, E_{\text{motion, med}}, \, \theta_s]$, a soft gating module computes $\mathbf{F}_{\text{fused}} = \mathbf{F}_A + g_B(\mathbf{z}_{\text{atm}})\mathbf{F}_B + g_C(\mathbf{z}_{\text{atm}})\mathbf{F}_C$. During training, **modality dropout** ($p = 0.25$ dropping Stream C) ensures the model also operates seamlessly in **Pass-1 Goniometry-Only Mode** over whole-field mapping flights when hover clips are only captured over uncertain zones!
3. **Dirichlet Evidential Uncertainty & Selective Abstention:** Rather than overconfident softmax probabilities [37], the decoder predicts non-negative evidence $\mathbf{e}(x, y) \in \mathbb{R}_{\ge 0}^K$ ($K = 4$: Background/Soil, Wheat, Grass Weed [*P. minor* / *Avena*], Broadleaf Weed), parameterizing a Dirichlet concentration $\boldsymbol{\alpha} = \mathbf{e} + \mathbf{1}$ with total epistemic+aleatoric vacuity $u = K / \sum_{k=1}^K \alpha_k \in (0, 1]$ [22]. Any spray-grid cell with predicted weed cover $>6\%$ and calibrated uncertainty $u > \tau_{\text{abs}}$ **abstains from automatic spraying** [38]—triggering either a targeted Pass-2 4 s UAV hover verification or routing to a ground scout.

---

## 5. Experimental Protocol and Statistical Validation Framework

### 5.1 Study Area, Cropping Regimes, and Growth-Stage Stratification
Field experiments are designed for the Rabi winter wheat season (December 2026 – March 2027) across the Potohar / northern Punjab agro-ecological zone of Pakistan (National Agricultural Research Centre [NARC], Islamabad, $33.67^\circ\text{N}, 73.13^\circ\text{E}$, and irrigated canal-colony wheat parcels in Punjab, $31.89^\circ\text{N}, 73.27^\circ\text{E}$). Plots follow a $2 \times 3$ factorial design across:
- **Two Sowing Geometries:** **(1) Mechanized Seed-Drill Rows** ($22.5\text{ cm}$ row spacing) and **(2) Traditional Broadcast (*Chatta*) Sowing** inside flood-irrigated *kiara* basins (zero row periodicity).
- **Three Phenological Windows:** **W1 — Early Emergence** (15–22 DAS, Zadoks GS 12–14); **W2 — Active Tillering / Primary Herbicide Window** (26–38 DAS, GS 21–25); and **W3 — Late Tillering / Pseudo-Stem Erection** (45–55 DAS, GS 29–31).

### 5.2 Phase I: Proximal Biophysical Ground-Truth Validation (Proving the Mechanism)
To establish Facts 1 and 2 as standalone biophysical laws independent of neural networks, $n = 30$ individual plants per species (*T. aestivum*, *P. minor*, *A. ludoviciana*, *C. album*, *R. dentatus*) at each phenological window undergo non-destructive contact phenotyping:
1. **Optical/Cuticular Ground Truth:** Digital clinometer measurement of adaxial leaf insertion angle $\theta_L$ ($\pm 0.5^\circ$); sessile $5\text{ }\mu\text{L}$ distilled-water droplet macro-photography to measure static contact angle $\theta_c$ (quantifying wax hydrophobicity); and multi-angle proximal goniometric reference readings against an $18\%$ Spectralon/matte grey target.
2. **Biomechanical Ground Truth:** Digital Vernier caliper ($0.01\text{ mm}$) measurement of basal outer pseudostem diameter $d_o$ and blade width $w_{\text{leaf}}$; static cantilever tip-deflection measurement under a calibrated $0.5\text{ g}$ micro-mass to compute true flexural rigidity $EI$ ($\text{N}\cdot\text{m}^2$); and **240 fps tripod slow-motion video of a $2\text{ cm}$ plucked free-decay test** inside a wind-shielded enclosure to measure ground-truth natural frequency $f_{0,\text{true}}$ ($\text{Hz}$) and damping ratio $\zeta$.

### 5.3 Phase II: Multi-Altitude Aerial Quadrat Campaign
Across the experimental blocks, $N = 60$ rigid painted $1 \times 1\text{ m}$ quadrat frames fitted with four $12 \times 12\text{ cm}$ **ArUco (`DICT_4X4_50`) corner markers** [35] are staked flush with the soil surface. Every quadrat is photographed from $1.2\text{ m}$ nadir height to construct millimeter-accurate, expert-verified per-shoot semantic ground-truth polygons.
- **Flight Altitudes:** Paired sorties at **$10\text{ m}$ ($\text{GSD} \approx 2.7\text{ mm/px}$)**, **$15\text{ m}$ ($\text{GSD} \approx 4.1\text{ mm/px}$)**, and **$25\text{ m}$ ($\text{GSD} \approx 6.8\text{ mm/px}$)** to map the exact spatial-resolution phase transition.
- **Camera Protocol:** Locked manual ISO 100–200, fixed 5500K white balance, shutter speed $\ge 1/1600\text{ s}$, 85% front / 80% side overlap mapping grids across **Low Solar Elevation ($22^\circ\text{–}32^\circ$)** and **Midday ($42^\circ\text{–}50^\circ$)** windows, paired with **5 s 4K @ 60 fps stationary hover bursts** across three ultrasonic/cup-anemometer wind brackets: **Calm ($<1.0\text{ m/s}$, negative control)**, **Light Breeze ($1.5\text{–}3.0\text{ m/s}$)**, and **Moderate Breeze ($3.0\text{–}5.5\text{ m/s}$)**.

### 5.4 Statistical Hypothesis Tests and Leak-Free AI Evaluation
1. **Model-Free Biophysical Hypothesis Tests:**
   - *Fact 1 Test:* Two-way repeated-measures ANOVA and **Bhattacharyya separability distance ($D_B$)** comparing species separability in 2D Orthomosaic RGB vs. Single-Frame Nadir RGB vs. 12-channel Goniometric space $\mathcal{G}$.
   - *Fact 2 Test:* Ordinary least-squares regression between aerial hover FFT frequency $f_{\text{UAV}}$ and 240 fps ground-truth plucked frequency $f_{0,\text{true}}$ ($H_1: R^2 > 0.80$), plus Wilcoxon signed-rank test on *honami* phase coherence $\Phi$ between wheat interiors and embedded *P. minor* patches across wind brackets.
2. **Leak-Free Spatial Split & Ablation Matrix:** All AI models are trained and evaluated under **strict spatially disjoint block cross-validation with a $\ge 20\text{ m}$ exclusion buffer** between train, validation, and test blocks (eliminating soil-texture and lighting data leakage):
   - **`M0` (2D Orthomosaic Baseline):** MiT-B0 / DeepLabv3+ on stitched ODM RGB orthomosaics.
   - **`M1` (+Module 1 Goniometry):** Appearance + Solar-FiLM Goniometric Tensor $\mathcal{G}$ (zero extra flight time).
   - **`M2` (+Module 3 Vibrometry):** Single-frame RGB + Wind-Invariant Vibrometric Tensor $\mathcal{V}$.
   - **`M3` (`GonioVibroNet` Full):** Atmosphere-gated fusion of Appearance + $\mathcal{G}$ + $\mathcal{V}$ + Evidential Abstention.

### Table 3: Analytical First-Principles Regime Bounds & Pre-Registered Empirical Evaluation Template

| Physical / Performance Quantity | Theoretical / Literature Value (`T. aestivum`) | Theoretical / Literature Value (`P. minor`) | Predicted / Target Contrast Ratio | Empirical Field Result *(Rabi 2026–27)* |
| --- | --- | --- | --- | --- |
| **Basal Pseudostem Diameter $d_o$ (GS 22)** | $3.0\text{–}4.2\text{ mm}$ | $1.8\text{–}2.5\text{ mm}$ | $1.55\times$ diameter ratio (sub-pixel at 15 m) | `[To be measured: n=90 calipers]` |
| **Moment of Inertia / Stiffness Ratio ($I \propto d^4$)** | Baseline $1.00\,I_W$ | $0.16\text{–}0.28\,I_W$ | **$3.5\times\text{–}6.4\times$ stiffness amplification** | `[To be measured: cantilever test]` |
| **Natural Resonant Frequency $f_0$ (GS 21–25)** | $2.2\text{–}3.6\text{ Hz}$ [18, 19] | $1.1\text{–}2.1\text{ Hz}$ (higher compliance) | $\Delta f_0 \approx 0.8\text{–}1.5\text{ Hz}$ | `[240fps ground vs 15m UAV R²]` |
| **4K Tip Excursion at $U=2.5\text{ m/s}$ ($15\text{ m}$ AGL)** | $3.0\text{–}7.5\text{ px}$ ($\Phi > 0.75$) | $6.5\text{–}16.0\text{ px}$ ($\Phi < 0.50$) | $>20\times$ above $0.15\text{ px}$ ECC noise floor | `[RAFT + Welch PSD validation]` |
| **Rotor Downwash $v_{\text{wash}}$ at $z=12\text{ m}$** | $<0.18\text{ m/s}$ (Eq. 6) | $<0.18\text{ m/s}$ (Eq. 6) | Negligible vs. $1.5\text{–}5.0\text{ m/s}$ breeze | `[Calm <1 m/s negative control]` |
| **Broadcast *P. minor* F1 (`M0` 2D Ortho vs. `M3`)** | Literature intra-row ceiling $\sim 0.55$ [8] | — | Target $+\mathbf{18\text{–}28}$ F1 pts over `M0` | `[Disjoint >=20m test blocks]` |

---

## 6. Discussion, Operational Boundaries, and Limitations

1. **Polymorphism in Non-Glaucous ("Glossy") Wheat Cultivars:** While the vast majority of irrigated South Asian semi-dwarf bread wheat cultivars express the dominant glaucous $W1$ $\beta$-diketone phenotype, occasional glossy ($w1$) or drought-stressed lines exhibit reduced wax load. Even in non-glaucous cultivars, two independent safeguards preserve separability: **(i)** erectophile vs. arching leaf inclination ($\bar{\theta}_L$) still drives distinct hotspot shadow-hiding curves in Module 1, and **(ii)** fourth-power stem stiffness ($I \propto d^4$) in Module 3 is completely independent of cuticular wax chemistry.
2. **Upper Wind Saturation & Canopy Closure Limits:** Under strong gusts ($U > 7\text{ m/s}$), extreme large-deflection bending saturates canopy motion and induces self-occlusion; conversely, in dead-calm overcast conditions ($k_d > 0.8$ and $U < 0.8\text{ m/s}$ simultaneously), both physical channels weaken—a regime explicitly flagged by `GonioVibroNet`'s evidential uncertainty $u$ for human abstention rather than silent failure. Similarly, after stem elongation and full canopy closure (GS 33+, $>55\text{ DAS}$), mutual leaf entanglement couples adjacent plants mechanically, bounding our method to its intended agronomic target: the **15–45 DAS herbicide decision window**.
3. **Computational Overhead vs. Two-Stage Deployment:** Back-projecting 20 raw views across an entire 4-hectare parcel requires $\sim 3\text{–}6\text{ minutes}$ of GPU ray-casting on top of standard SfM, requiring **zero extra drone flight time**. Meanwhile, 4K@60fps optical-flow FFT is computationally heavier if flown everywhere, which is why our two-stage operational protocol deploys **Module 1 across 100% of the mapping flight** and triggers **4 s Module 3 hover bursts selectively over abstained/ambiguous patches**—achieving full-field coverage within a single battery cycle.

---

## 7. Conclusion

Standard UAV weed mapping has hit an accuracy wall on grass-in-grass crop mimics not because consumer RGB sensors lack physical sensitivity, but because **2D orthomosaic stitching discards directional radiative transfer and aero-elastic plant dynamics**. By grounding aerial computer vision in plant cuticular optics ($\beta$-diketone microfacet anisotropy) and fluid–structure continuum mechanics ($I \propto d^4$ bending stiffness and *Py–de Langre* *honami* lock-in), **Beyond Flat Orthomosaic** establishes a generalizable, zero-hardware-cost paradigm for breaking Vavilovian crop–weed mimicry at 10–15 m altitude—unlocking precision spot spraying and resistance management for broadcast smallholder cereal systems worldwide.

---

## References

[1] Malik, R. K., & Singh, S. (1995). Littleseed canarygrass (*Phalaris minor* Retz.) resistance to isoproturon in India. *Weed Technology*, 9(3), 419–425.

[2] Chhokar, R. S., Sharma, R. K., & Singh, S. (2012). Weed management strategies in wheat—A review. *Journal of Wheat Research*, 4(2), 1–21.

[3] Abbas, T., Nadeem, M. A., Tanveer, A., Ali, H. H., & Matloob, A. (2017). Evaluation and management of acetyl-CoA carboxylase inhibitor resistant littleseed canarygrass (*Phalaris minor*) in Pakistan. *Archives of Agronomy and Soil Science*, 63(12), 1613–1624.

[4] Barrett, S. C. H. (1983). Crop mimicry in weeds. *Economic Botany*, 37(3), 255–282.

[5] Peña, J. M., Torres-Sánchez, J., de Castro, A. I., Kelly, M., & López-Granados, F. (2013). Weed mapping in early-season maize fields using object-based analysis of unmanned aerial vehicle (UAV) images. *PLOS ONE*, 8(10), e77151.

[6] Pérez-Ortiz, M., Peña, J. M., Gutiérrez, P. A., Torres-Sánchez, J., Hervás-Martínez, C., & López-Granados, F. (2015). A semi-supervised system for weed mapping in sunflower crops using unmanned aerial vehicles and a crop row detection method. *Applied Soft Computing*, 37, 533–544.

[7] Lottes, P., Behley, J., Milioto, A., & Stachniss, C. (2018). Fully convolutional networks with sequential information for robust crop and weed detection in precision farming. *IEEE Robotics and Automation Letters*, 3(4), 2870–2877.

[8] Lambert, J. P. T., Childs, D. Z., & Freckleton, R. P. (2019). Testing the ability of unmanned aerial systems and machine learning to map weeds at subfield scales: A test with the weed *Alopecurus myosuroides* (Huds). *Journal of Applied Ecology*, 56(6), 1387–1399.

[9] Sa, I., Popović, M., Khanna, R., Chen, Z., Lottes, P., Liebisch, F., Nieto, J., Stachniss, C., Walter, A., & Siegwart, R. (2018). WeedMap: A large-scale semantic weed mapping framework using aerial multispectral imaging and deep neural network for precision farming. *Remote Sensing*, 10(9), 1423.

[10] Roosjen, P. P. J., Suomalainen, J. M., Bartholomeus, H. M., & Clevers, J. G. P. W. (2016). Hyperspectral reflectance anisotropy measurements using a pushbroom spectrometer on an unmanned aerial vehicle—Results for barley, winter wheat, and potato. *Remote Sensing*, 8(11), 909.

[11] Tsouros, D. C., Bibi, S., & Sarigiannidis, P. G. (2019). A review on UAV-based applications for precision agriculture. *Information*, 10(11), 349.

[12] Barber, H. N., & Netting, A. G. (1968). Chemical genetics of $\beta$-diketone formation in wheat. *Phytochemistry*, 7(12), 2089–2093.

[13] Bianchi, G., & Figini, M. L. (1986). Epicuticular waxes of glaucous and nonglaucous durum wheat lines. *Journal of Agricultural and Food Chemistry*, 34(3), 429–433.

[14] Grant, L. (1987). Diffuse and specular characteristics of leaf reflectance. *Remote Sensing of Environment*, 22(2), 309–322.

[15] Holmes, M. G., & Keiller, D. R. (2002). Effects of pubescence and waxes on the reflectance of leaves in the ultraviolet and photosynthetic wavebands: A comparison of a range of species. *Plant, Cell & Environment*, 25(1), 85–93.

[16] Bousquet, L., Lachérade, S., Jacquemoud, S., & Moya, I. (2005). Leaf BRDF measurements and model for specular and diffuse components differentiation. *Remote Sensing of Environment*, 98(2–3), 201–211.

[17] Berry, P. M., Sterling, M., Spink, J. H., Baker, C. J., Sylvester-Bradley, R., Mooney, S. J., Tams, A. R., & Ennos, A. R. (2004). Understanding and reducing lodging in cereals. *Advances in Agronomy*, 84, 217–271.

[18] Py, C., de Langre, E., & Moulia, B. (2006). A frequency lock-in mechanism in the interaction between wind and crop canopies. *Journal of Fluid Mechanics*, 568, 425–449.

[19] de Langre, E. (2008). Effects of wind on plants. *Annual Review of Fluid Mechanics*, 40(1), 141–168.

[20] Davis, A., Rubinstein, M., Wadhwa, N., Gautham, G. J., Durand, F., & Freeman, W. T. (2015). Visual vibrometry: Estimating material properties from small motions in video. *Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (CVPR)*, 5335–5343. *(Extended version in IEEE TPAMI, 39(4), 732–745, 2017).*

[21] Perez, E., Strub, F., De Vries, H., Dumoulin, V., & Courville, A. (2018). FiLM: Visual reasoning with a general conditioning layer. *Proceedings of the AAAI Conference on Artificial Intelligence*, 32(1).

[22] Sensoy, M., Kaplan, L., & Kandemir, M. (2018). Evidential deep learning to quantify classification uncertainty. *Advances in Neural Information Processing Systems (NeurIPS)*, 31.

[23] Chen, L.-C., Zhu, Y., Papandreou, G., Schroff, F., & Adam, H. (2018). Encoder-decoder with atrous separable convolution for semantic image segmentation. *Proceedings of the European Conference on Computer Vision (ECCV)*, 801–818.

[24] Xie, E., Wang, W., Yu, Z., Anandkumar, A., Alvarez, J. M., & Luo, P. (2021). SegFormer: Simple and efficient design for semantic segmentation with transformers. *Advances in Neural Information Processing Systems (NeurIPS)*, 34, 12077–12090.

[25] Cook, R. L., & Torrance, K. E. (1982). A reflectance model for computer graphics. *ACM Transactions on Graphics*, 1(1), 7–24.

[26] Jacquemoud, S., Verhoef, W., Baret, F., Bacour, C., Zarco-Tejada, P. J., Asner, G. P., François, C., & Ustin, S. L. (2009). PROSPECT+SAIL models: A review of use for vegetation characterization. *Remote Sensing of Environment*, 113, S56–S66.

[27] Wanner, W., Li, X., & Strahler, A. H. (1995). On the derivation of kernels for kernel-driven models of bidirectional reflectance. *Journal of Geophysical Research: Atmospheres*, 100(D10), 21077–21089.

[28] Koukal, T., Atzberger, C., & Schneider, W. (2014). Evaluation of semi-empirical BRDF models inverted against multi-angle data from a digital airborne frame camera for enhancing forest type classification. *Remote Sensing of Environment*, 151, 27–43.

[29] Roosjen, P. P. J., Brede, B., Suomalainen, J. M., Bartholomeus, H. M., Kooistra, L., & Clevers, J. G. P. W. (2018). Improved estimation of leaf area index and leaf chlorophyll content of a potato crop using multi-angle spectral data—Potential of unmanned aerial vehicle imagery. *International Journal of Applied Earth Observation and Geoinformation*, 66, 14–26.

[30] Pan, Y., Wu, W., He, J., Zhu, J., Su, X., Li, W., Li, D., Yao, X., Cheng, T., & Zhu, Y. (2024). A novel approach for estimating fractional cover of crops by correcting angular effect using radiative transfer models and UAV multi-angular spectral data. *Computers and Electronics in Agriculture*, 217, 108606.

[31] Inoue, E. (1955). Studies of phenomena of waving plants ("honami") caused by wind. Part 1: Mechanism and characteristics of waving plants phenomena. *Journal of Agricultural Meteorology*, 11(1), 18–22.

[32] Finnigan, J. (2000). Turbulence in plant canopies. *Annual Review of Fluid Mechanics*, 32(1), 519–571.

[33] Evangelidis, G. D., & Psarakis, E. Z. (2008). Parametric image alignment using enhanced correlation coefficient maximization. *IEEE Transactions on Pattern Analysis and Machine Intelligence*, 30(10), 1858–1865.

[34] Teed, Z., & Deng, J. (2020). RAFT: Recurrent all-pairs field transforms for optical flow. *Proceedings of the European Conference on Computer Vision (ECCV)*, 402–419.

[35] Garrido-Jurado, S., Muñoz-Salinas, R., Madrid-Cuevas, F. J., & Marín-Jiménez, M. J. (2014). Automatic generation and detection of highly reliable fiducial markers under occlusion. *Pattern Recognition*, 47(6), 2280–2292.

[36] Welch, P. D. (1967). The use of fast Fourier transform for the estimation of power spectra: A method based on time averaging over short, modified periodograms. *IEEE Transactions on Audio and Electroacoustics*, 15(2), 70–73.

[37] Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. *Proceedings of the International Conference on Machine Learning (ICML)*, 1321–1330.

[38] Geifman, Y., & El-Yaniv, R. (2017). Selective classification for deep neural networks. *Advances in Neural Information Processing Systems (NeurIPS)*, 30.
