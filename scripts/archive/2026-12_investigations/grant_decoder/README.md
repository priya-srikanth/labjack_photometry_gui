# Position decoding (grant decoder, corrected labels)

`grant_decoder_position.py` is the validated rebuild of the grant decoder (`glm_final.py`: L2 logistic regression,
C = 1, five folds by block, balanced accuracy, block-shuffle null) for laterality, distance, azimuth and six-way
position. Labels: `LABELS=cue` (default, correct: position bits at the cue). `LABELS=strobe` reproduces the old
shifted labels and exists only to validate the rebuild against the 12/4 run. Paths point at the MICROSCOPE share;
working copy, caches, logs and results: `Photometry/decoding/20261208_azimuth_grant_decoder/`.
