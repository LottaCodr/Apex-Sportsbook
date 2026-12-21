const base = require('./app.json').expo;
const isDevelopment = process.env.APP_ENV === 'development';

module.exports = {
  ...base,
  android: {
    ...base.android,
    usesCleartextTraffic: isDevelopment,
  },
  ios: {
    ...base.ios,
    infoPlist: {
      ...base.ios?.infoPlist,
      NSAppTransportSecurity: {
        NSAllowsArbitraryLoads: isDevelopment,
      },
    },
  },
};
