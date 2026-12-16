// Config plugin: keep CMake's own limit on object file paths in the Android build.
//
// Expo SDK 58 sets CMAKE_OBJECT_PATH_MAX=1024 for every native module, which
// stops CMake from shortening long object file paths. Ninja then has to create
// them as they are, and without Windows long-path support it cannot: from a
// checkout like C:\Users\<name>\Documents\<folder>\KanTanJi\frontend the
// deepest ones reach about 266 characters, past Windows' 260, and the C++ build
// fails with "ninja: error: mkdir(...): No such file or directory".
//
// `0` opts out (the expo.android.cmakeObjectPathMax Gradle property, read by
// expo-modules-autolinking's Gradle plugin) and keeps CMake's defaults, which
// shorten those paths as they did under SDK 57. A config plugin rather than an
// edit to android/gradle.properties because `expo prebuild` regenerates android/.
const { withGradleProperties } = require('expo/config-plugins');

const KEY = 'expo.android.cmakeObjectPathMax';

module.exports = function withCmakeObjectPathMax(config) {
  return withGradleProperties(config, (cfg) => {
    cfg.modResults = cfg.modResults.filter((item) => !(item.type === 'property' && item.key === KEY));
    cfg.modResults.push({ type: 'property', key: KEY, value: '0' });
    return cfg;
  });
};
