# Japanese dictionary data

`jmdict.jsonl.gz` and `kanjidic.jsonl.gz` are compact forms of **JMdict** and **KANJIDIC2**,
made by `scripts/build_japanese_dictionary.py` from the files published at
https://www.edrdg.org/pub/Nihongo/ (`JMdict_e.gz`, `kanjidic2.xml.gz`). `EDITION` holds the
date of the JMdict file they were made from.

These files are the property of the Electronic Dictionary Research and Development Group and
are used in conformance with the Group's licence (https://www.edrdg.org/edrdg/licence.html),
the Creative Commons Attribution-ShareAlike 4.0 licence. The compact files here are likewise
shared under CC BY-SA 4.0. The app credits them where it credits its other sources.

The `dictionary-*.sqlite` file beside them is unpacked from these two when the server image
is built (or on first use) and is not kept in the repository.
