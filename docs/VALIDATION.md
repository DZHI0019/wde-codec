# Validation and listening protocol

## Previous 0.2 public-domain recording experiment

24-second excerpt of *Amazing Grace* performed by Joannie (vocals) and Randy (guitar), Rocks From The Garden (2006-06-03), [source and author public-domain dedication](https://commons.wikimedia.org/wiki/File:Amazing_Grace_with_vocals_and_guitar_by_Rocks_From_The_Garden_-_20060603.ogg). Ogg SHA-1 `0fbd57e2f492f9e42e6ce59f1daf947b8c77b1f3` matched Commons metadata. Already lossy source, not a master. No claim that these results establish a listener preference or general law.

| Profile | Actual kb/s | Codec-only aligned waveform correlation | Optional time-remix correlation |
|---:|---:|---:|---:|
| 0 | 129.179 | .997633 | not applied |
| 1 | 322.679 | .997558 | .432085 |
| 2 | 1422.791 | .913900 | -.003033 |

Conventional MP3 128 and 320 kb/s yielded .999839 and .999998 on the same reference; the low and middle wdε differences are very small. Correlation is particularly sensitive to timing and cannot replace a perceptual score. The optional remix metric is deliberately kept separate.

## Suggested next evaluation

Use several licensed or original speech, singing, instrumental and dense music clips. Predefine the experiment, keep level matched at low playback volume, randomize identities, include the clean reference and a conventional codec reference, separate codec-only and temporal remix, and score fidelity and aesthetic interest separately. An informal protocol can be inspired by [ITU-R BS.1534-3](https://www.itu.int/rec/R-REC-BS.1534-3-201510-I/en); do not label it an ITU-compliant MUSHRA test without meeting the standard. Objective measurements (including [BS.1387](https://www.itu.int/rec/R-REC-BS.1387/en)) are supplemental, not substitutes for listener evaluation. Report per-clip and aggregate results, including counterexamples, avoid optimizing listener discomfort. No human listening study has been conducted for this release candidate.

## 0.3.2 RC1 expanded measurements

Run `python examples/validation_corpus.py --clip name=source.wav` (repeat for each authorized source). It generates five additional original/edge cases, compares all three profiles against the native converted reference and a source-rate two-channel reference, checks independent JS raw reconstruction, and separately compares conservative previews. Silence or zero-energy denominator uses JSON null, not a made-up score. The corpus includes spoken male/female narration, vocals/guitar, strings and jazz with pinned attribution in [MEDIA_CREDITS](MEDIA_CREDITS.md). Several stereo/common-reference counterexamples are expected because profile 2 preserves stereo while profiles 0/1 downmix; do not claim universal perceptual monotonicity.

`examples/blind_pack.py` creates random-label, common-rate/length, downward-only RMS-matched samples and an empty rating worksheet. See [LISTENING_PROTOCOL](LISTENING_PROTOCOL.zh-CN.md). No real participant ratings are available.
