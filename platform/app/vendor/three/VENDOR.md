# three.js 0.160.0, vendored

- `three.module.min.js` is `build/three.module.min.js` of the npm package `three@0.160.0` (MIT; `LICENSE` here).
- `OrbitControls.js` is `examples/jsm/controls/OrbitControls.js` of the same package, with one change: its import
  `from 'three'` reads `from './three.module.min.js'`, since the portal's content security policy admits only its
  own scripts and no import map.
- sha256 of the package tarball `three-0.160.0.tgz`: 1ee2f935c4f555814b388e87b5ef78a44856bd2e9d0feb88643a6e193fb42856
