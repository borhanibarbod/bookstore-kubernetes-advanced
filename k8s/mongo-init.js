// Run by the official Mongo image when initializing an empty data directory.
const catalog = db.getSiblingDB("BOOKSTORE");
catalog.createUser({
    user: process.env.MONGO_APP_USERNAME,
    pwd: process.env.MONGO_APP_PASSWORD,
    roles: [{role: "readWrite", db: "BOOKSTORE"}]
});
catalog.createCollection("books");
catalog.books.createIndex({isbn: 1}, {unique: true});
catalog.books.insertOne({
    isbn: "0000000000000",
    title: "Example catalog entry",
    category: "Demo",
    year: 2026
});
