import json
import os


class DataLoader:
    @staticmethod
    def load_json(path, name):
        with open(os.path.join(path, "data", name + ".json")) as f:
            return json.load(f)
