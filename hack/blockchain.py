import hashlib
import datetime


class Block:
    def __init__(self, index, previous_hash, data):
        self.index = index
        self.timestamp = str(datetime.datetime.now())
        self.data = data
        self.previous_hash = previous_hash
        self.hash = self.calculate_hash()

    def calculate_hash(self):
        value = str(self.index) + self.timestamp + str(self.data) + self.previous_hash
        return hashlib.sha256(value.encode()).hexdigest()


class SmartContract:
    def __init__(self, sender, receiver, amount):
        self.sender = sender
        self.receiver = receiver
        self.amount = amount

    def execute(self):
        if self.amount > 0:
            return f"{self.sender} sent {self.amount} coins to {self.receiver}"
        else:
            return "Invalid transaction"


class Blockchain:
    def __init__(self):
        self.chain = [self.create_genesis_block()]

    def create_genesis_block(self):
        return Block(0, "0", "Genesis Block")

    def get_last_block(self):
        return self.chain[-1]

    def add_block(self, contract):
        result = contract.execute()
        previous_block = self.get_last_block()

        new_block = Block(
            len(self.chain),
            previous_block.hash,
            result
        )

        self.chain.append(new_block)

    def is_valid(self):
        for i in range(1, len(self.chain)):
            current = self.chain[i]
            previous = self.chain[i - 1]

            if current.hash != current.calculate_hash():
                return False

            if current.previous_hash != previous.hash:
                return False

        return True


# Create blockchain
blockchain = Blockchain()

# Create smart contracts
contract1 = SmartContract("Alice", "Bob", 50)
contract2 = SmartContract("Bob", "Charlie", 25)

# Execute contracts and add to blockchain
blockchain.add_block(contract1)
blockchain.add_block(contract2)

# Display blockchain
for block in blockchain.chain:
    print("Index:", block.index)
    print("Data:", block.data)
    print("Hash:", block.hash)
    print("Previous:", block.previous_hash)
    print("-----------")

print("Blockchain valid:", blockchain.is_valid())