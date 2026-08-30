"""Écriture des masques : NIfTI pour le ML, DICOM SEG pour la visionneuse.

Change quand le format d'échange change — indépendamment du rapport ou du contrat."""

from __future__ import annotations

import pathlib

import numpy as np


def write_masks(dest: pathlib.Path, seg, spacing, z0: float) -> list[pathlib.Path]:
    import nibabel as nib
    dz, dy, dx = spacing
    affine = np.diag([-dx, -dy, dz, 1.0])
    affine[:3, 3] = [0.0, 0.0, float(z0)]
    ecrits = []
    for side, m in seg.sides.items():
        f = dest / f"mask_{side}.nii.gz"
        nib.save(nib.Nifti1Image(np.transpose(m, (2, 1, 0)).astype(np.uint8), affine), f)
        ecrits.append(f)
    return ecrits


def write_dicom_seg(dest: pathlib.Path, series_, kept, seg, software_version="0.2.0"):
    """Écrit un DICOM SEG à deux segments, aligné sur les coupes sources par SOPInstanceUID.

    `source_images` doit être **exactement** la sous-série que couvre le masque, dans le
    même ordre que l'axe z du volume : c'est cet ordre que `pixel_array` suit frame par
    frame. Une permutation ici décalerait le masque sans qu'aucune erreur ne soit levée.
    """
    import warnings as _warnings

    import highdicom as hd
    import pydicom
    from highdicom.sr.coding import CodedConcept

    sources = [pydicom.dcmread(series_.files[i]) for i in kept]
    pix = np.zeros(seg.sides["right"].shape, dtype=np.uint8)
    pix[seg.sides["right"]] = 1
    pix[seg.sides["left"]] = 2

    descriptions = [
        hd.seg.SegmentDescription(
            segment_number=numero,
            segment_label=label,
            segmented_property_category=CodedConcept("91723000", "SCT", "Anatomical structure"),
            segmented_property_type=CodedConcept("69105007", "SCT", "Carotid artery structure"),
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name="TotalSegmentator", version="2.18.0",
                family=CodedConcept("113407", "DCM", "Segmentation")),
        )
        for numero, label in ((1, "Right carotid artery"), (2, "Left carotid artery"))
    ]

    # highdicom avertit que `PatientName` n'a qu'une composante : c'est le pseudonyme posé
    # par l'anonymisation du CHU ("CT_0351503614"), il n'y a rien à corriger.
    with _warnings.catch_warnings():
        _warnings.filterwarnings("ignore", message="The string.*person name.*")
        objet = hd.seg.Segmentation(
            source_images=sources, pixel_array=pix,
            segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
            segment_descriptions=descriptions,
            series_instance_uid=hd.UID(), series_number=99,
            sop_instance_uid=hd.UID(), instance_number=1,
            manufacturer="DeepBridge", manufacturer_model_name="deepbridge-ml",
            software_versions=software_version, device_serial_number="analysis_bundle",
            omit_empty_frames=True,
        )
    f = dest / "carotid_seg.dcm"
    objet.save_as(f)
    return f, int(objet.NumberOfFrames)

