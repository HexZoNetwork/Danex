const stub = new Proxy(function () {}, {
    get: (_target, property) => {
        if (property === '__esModule') {
            return false;
        }
        if (property === 'then') {
            return undefined;
        }

        return stub;
    },
    apply: () => stub,
    construct: () => stub,
});

module.exports = stub;
