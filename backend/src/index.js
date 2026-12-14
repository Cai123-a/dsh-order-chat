import { createApp, readConfig } from './app.js';
import { openOrders } from './orders.js';
import { openExtensions } from './extensions.js';

const config = readConfig();
const orders = openOrders(config.filename);
const extensions = openExtensions(config.filename);
const server = createApp(config, orders, extensions).listen(config.port, '127.0.0.1', () => {
  console.log('订单 API · http://127.0.0.1:' + config.port + ' · ' + config.mode);
});

function stop() {
  server.close(() => {
    extensions.close();
    orders.close();
  });
}

process.once('SIGINT', stop);
process.once('SIGTERM', stop);
