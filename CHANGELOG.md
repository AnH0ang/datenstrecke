# Changelog

## [0.3.0](https://github.com/AnH0ang/datenstrecke/compare/v0.2.0...v0.3.0) (2026-12-27)


### Features

* Add 26 transformation ops, and make 14 ops nodes on the canvas ([#49](https://github.com/AnH0ang/datenstrecke/issues/49)) ([1b63f8d](https://github.com/AnH0ang/datenstrecke/commit/1b63f8df85d2d5722323b663f973a8f7645535b0))
* Add an assistant that changes flows with your own language model ([#61](https://github.com/AnH0ang/datenstrecke/issues/61)) ([553eccc](https://github.com/AnH0ang/datenstrecke/commit/553ecccf5802c393d771685331d6754705401616))
* Add an MCP server for AI agents ([#46](https://github.com/AnH0ang/datenstrecke/issues/46)) ([36eb65a](https://github.com/AnH0ang/datenstrecke/commit/36eb65a3f1dfad73c1eac328a20baeaf505804b7))
* Add connections for six databases and Iceberg catalogs ([#60](https://github.com/AnH0ang/datenstrecke/issues/60)) ([1ae807d](https://github.com/AnH0ang/datenstrecke/commit/1ae807da517b547705670e173f7c806e3d6c237b))
* Add notes, typed tables, disabling and column renames to the canvas ([#50](https://github.com/AnH0ang/datenstrecke/issues/50)) ([8e78c6e](https://github.com/AnH0ang/datenstrecke/commit/8e78c6e97b97de5489beb7140e3d162b440a525f))
* Add step switches, groups, suggestions, samples and column summaries to the query builder ([#53](https://github.com/AnH0ang/datenstrecke/issues/53)) ([2075598](https://github.com/AnH0ang/datenstrecke/commit/2075598f8c1fd4ea4442e0fa0e022e25d159ca43))
* Compare algorithms with train_auto, and add what AutoML tools have ([#48](https://github.com/AnH0ang/datenstrecke/issues/48)) ([af33a29](https://github.com/AnH0ang/datenstrecke/commit/af33a2955f7146bbd6d606eee67918919b64e2ff))
* Explain models, choose thresholds and find where they fail ([#52](https://github.com/AnH0ang/datenstrecke/issues/52)) ([a7d081b](https://github.com/AnH0ang/datenstrecke/commit/a7d081b02c95070edc81ede32357c7cf773b4372))
* Explore data with charts, correlations, column profiles, filters and SQL ([#47](https://github.com/AnH0ang/datenstrecke/issues/47)) ([1cca1f6](https://github.com/AnH0ang/datenstrecke/commit/1cca1f6a33f3e0a8811595cedbe0ce1657945ed0))


### Bug Fixes

* Bring the forms of steps back, and make limit, unpivot and transpose nodes ([#55](https://github.com/AnH0ang/datenstrecke/issues/55)) ([2ab1130](https://github.com/AnH0ang/datenstrecke/commit/2ab113082bbc4e443783a14c3539fa9dad211b17))
* **engine:** Let init of an installed package create a project that locks ([#63](https://github.com/AnH0ang/datenstrecke/issues/63)) ([3bc1792](https://github.com/AnH0ang/datenstrecke/commit/3bc1792b730ccf3790900ee39ff20a8156b414c4))
* **engine:** Score drift with NaN values, and clear the pyrefly warnings ([#57](https://github.com/AnH0ang/datenstrecke/issues/57)) ([f82f771](https://github.com/AnH0ang/datenstrecke/commit/f82f77141ebaa0b139dc19f5977ec5469b758ec4))

## [0.2.0](https://github.com/AnH0ang/datenstrecke/compare/v0.1.0...v0.2.0) (2026-12-27)


### Features

* Add a bike share example that uses every feature ([#36](https://github.com/AnH0ang/datenstrecke/issues/36)) ([adbc64d](https://github.com/AnH0ang/datenstrecke/commit/adbc64defb06735707b241563e993a8cd4bf5a63))
* **docker:** Prepare Temporal in pre_start steps instead of two services ([#34](https://github.com/AnH0ang/datenstrecke/issues/34)) ([c136161](https://github.com/AnH0ang/datenstrecke/commit/c1361611d86f80d410f468152eb52c03ede49761))
* **docker:** Run the official Caddy image as the proxy ([#31](https://github.com/AnH0ang/datenstrecke/issues/31)) ([cd8682c](https://github.com/AnH0ang/datenstrecke/commit/cd8682cb093a62d344de0589a042d8a8fac0cdab))
* **frontend:** Add nodes from a plus on the edge of a dataset ([#38](https://github.com/AnH0ang/datenstrecke/issues/38)) ([418be25](https://github.com/AnH0ang/datenstrecke/commit/418be25120cc7932d02d9c213157fd253f6924d7))
* **frontend:** Use TanStack Form for every form ([#37](https://github.com/AnH0ang/datenstrecke/issues/37)) ([ecf06a0](https://github.com/AnH0ang/datenstrecke/commit/ecf06a06f970c4e2c27650be67ffb4434bfc0b64))


### Bug Fixes

* **engine:** Never write a dataset back to the connection it is read from ([#35](https://github.com/AnH0ang/datenstrecke/issues/35)) ([c67b2a9](https://github.com/AnH0ang/datenstrecke/commit/c67b2a983e738b404f38cde6ab3edc34c9c10a59))
* **frontend:** Make the views of the Studio consistent ([#39](https://github.com/AnH0ang/datenstrecke/issues/39)) ([68f21cb](https://github.com/AnH0ang/datenstrecke/commit/68f21cbad0d64f44b7ee2d930ba43ed6c5dcdb3d))
* Report honest scores for tuned models, and stop publishing when flow tests fail ([#41](https://github.com/AnH0ang/datenstrecke/issues/41)) ([9a80fcc](https://github.com/AnH0ang/datenstrecke/commit/9a80fcc21d2ff446c4640cbe36b94d15f182c884))


### Performance Improvements

* **server:** Parse flows once and load less for the lists ([#33](https://github.com/AnH0ang/datenstrecke/issues/33)) ([fb0d5fd](https://github.com/AnH0ang/datenstrecke/commit/fb0d5fd755e5a43f979000d0882e176616a35298))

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
