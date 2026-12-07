import { calculateTotal } from "./utils.js";

function greetUser(name) {
    return `Hello, ${name}!`;
}

class User {
    constructor(name) {
        this.name = name;
    }

    greet() {
        return greetUser(this.name);
    }
}

const total = calculateTotal(100, 20);

console.log(total);