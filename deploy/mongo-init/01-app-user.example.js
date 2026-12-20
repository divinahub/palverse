// Runs once on first Mongo start. Values come from env vars (mongo.env), never hard-coded.
db.getSiblingDB('palverse').createUser({
  user: process.env.MONGO_APP_USER,
  pwd: process.env.MONGO_APP_PASSWORD,
  roles: [{ role: 'readWrite', db: 'palverse' }],
});
