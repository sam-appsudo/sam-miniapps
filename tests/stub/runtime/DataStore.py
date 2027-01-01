class DataStore:
    disk = {}

    @classmethod
    def set(cls, key, value, callback):
        cls.disk[key] = value
        callback(True)

    @classmethod
    def get(cls, key, callback):
        callback(cls.disk.get(key))
