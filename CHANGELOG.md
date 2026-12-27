# Changelog

## 0.1.0 (2026-12-27)


### ⚠ BREAKING CHANGES

* Simplify the backend, and call data nodes datasets ([#18](https://github.com/AnH0ang/datenstrecke/issues/18))
* Split flows into data nodes and transforms with ports ([#16](https://github.com/AnH0ang/datenstrecke/issues/16))

### Features

* **docker:** Publish the images to ghcr.io with each release ([#30](https://github.com/AnH0ang/datenstrecke/issues/30)) ([929f049](https://github.com/AnH0ang/datenstrecke/commit/929f049aedd3209876c84d73b99ef18700b69a09))
* Edit the code of a python transform in the Studio ([#26](https://github.com/AnH0ang/datenstrecke/issues/26)) ([38499fa](https://github.com/AnH0ang/datenstrecke/commit/38499fa3ac2b6626a5baf0511e17f9ca58610f91))
* **frontend:** Give the Studio a neobrutalist look in beige ([#2](https://github.com/AnH0ang/datenstrecke/issues/2)) ([c6ebc4a](https://github.com/AnH0ang/datenstrecke/commit/c6ebc4a9b04e2194ad9611db1538ba9efe311e98))
* **frontend:** Let nodes be moved in the flow builder, and calm the layout ([#7](https://github.com/AnH0ang/datenstrecke/issues/7)) ([1ec0795](https://github.com/AnH0ang/datenstrecke/commit/1ec07951454209748acf310e3884d8a2ef67ffa7))
* initial implementation of datenstrecke ([9862a9a](https://github.com/AnH0ang/datenstrecke/commit/9862a9ac7e98323695ccbde6eac685dd1ae7a0a1))
* Let people sign up where password sign-in is on ([#11](https://github.com/AnH0ang/datenstrecke/issues/11)) ([2ca9bf2](https://github.com/AnH0ang/datenstrecke/commit/2ca9bf23ef1fee9b245eb5d56da9f62ea8f9aa0a))
* **server:** Log through structlog ([#6](https://github.com/AnH0ang/datenstrecke/issues/6)) ([8b6ff0b](https://github.com/AnH0ang/datenstrecke/commit/8b6ff0b43a8831acfce9f54e56a3b272b3be26e2))
* **server:** Log what services do in the background ([#12](https://github.com/AnH0ang/datenstrecke/issues/12)) ([d2cecac](https://github.com/AnH0ang/datenstrecke/commit/d2cecac4350f9c7d2c571eed082df4762c9e040e))
* Split flows into data nodes and transforms with ports ([#16](https://github.com/AnH0ang/datenstrecke/issues/16)) ([97f0fb1](https://github.com/AnH0ang/datenstrecke/commit/97f0fb1b9285dab78662fc3151e14ab819bd70f6))
* Train models with custom Python code ([#23](https://github.com/AnH0ang/datenstrecke/issues/23)) ([ebd689e](https://github.com/AnH0ang/datenstrecke/commit/ebd689e151de1177c5c1dda56a53299d740450ce))


### Bug Fixes

* **docker:** Check Postgres over TCP, so the first start waits for it ([#20](https://github.com/AnH0ang/datenstrecke/issues/20)) ([614e10c](https://github.com/AnH0ang/datenstrecke/commit/614e10c4f6acd6af9cb21f91390e26d8ae8c51e9))
* **frontend:** Align layout across the Studio and keep plots inside their cards ([#4](https://github.com/AnH0ang/datenstrecke/issues/4)) ([756f615](https://github.com/AnH0ang/datenstrecke/commit/756f61502c439cdede5c1a6785dc806a780a2045))
* **frontend:** Draw the wires of a flow straight or curved, without needless kinks ([#27](https://github.com/AnH0ang/datenstrecke/issues/27)) ([d14a2d9](https://github.com/AnH0ang/datenstrecke/commit/d14a2d9c38df7aeaa14af0dca15280b311de9e4f))
* **server:** Align with the HackSoft style guide, and fix what the differences broke ([#25](https://github.com/AnH0ang/datenstrecke/issues/25)) ([4d6d4ce](https://github.com/AnH0ang/datenstrecke/commit/4d6d4ce1bc9b306fb018ea7321c88c3f6acd3629))


### Code Refactoring

* Simplify the backend, and call data nodes datasets ([#18](https://github.com/AnH0ang/datenstrecke/issues/18)) ([2dfabb3](https://github.com/AnH0ang/datenstrecke/commit/2dfabb343c74357b0beee42ca91f390f1a9d8d89))
