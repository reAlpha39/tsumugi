# Bundled tools

## KirikiriTools

Binaries from [KirikiriTools](https://github.com/arcusmaximus/KirikiriTools), release tag `1.7`
(<https://github.com/arcusmaximus/KirikiriTools/releases/tag/1.7>), MIT license: see `LICENSE-KirikiriTools.txt`.
Downloaded unmodified from the release assets; the license comes from the repository's `master` branch.

SHA-256 (`shasum -a 256`):

```
c6f4a6f4d74cd293777cd321cefdeae88ff4dd344c4f2a0bcbc88840aa717cb6  tools/Xp3Pack.exe
db129121b210891eaa9a70e754dfea3399392a3f91bf8a004dedd84c1134ac6c  tools/KirikiriDescrambler.exe
52745037818beb55ef3c3006342658080b652f81fc652020780904ed2cf358d2  tools/version.dll
```

## VNTranslationTools

`VNTextPatch/` is the `VNTextPatch` folder of `VNTranslationTools.zip` from
[VNTranslationTools](https://github.com/arcusmaximus/VNTranslationTools), release tag `v0.0.41`
(<https://github.com/arcusmaximus/VNTranslationTools/releases/tag/v0.0.41>), MIT license: see `LICENSE-VNTranslationTools.txt`.
It needs .NET Framework 4.8. The release assets are unmodified except `VNTextPatch/VNTextPatch.exe.config`, which sets
`ProportionalLineWidth` and `SecondaryProportionalLineWidth` to `1000000`, so VNTextPatch does not wrap `.scn` messages (the app wraps them).
The license comes from the repository's `v0.0.41` tag.

SHA-256 of the release zip (`shasum -a 256`):

```
37fc44f2c2fb73190b783df44bb58b60ce44e70131942f262ee3bf17dfa12439  VNTranslationTools.zip
```
