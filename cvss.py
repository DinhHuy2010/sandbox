import random

BASE = {
    "AV": ["N", "A", "L", "P"],
    "AC": ["L", "H"],
    "AT": ["N", "P"],
    "PR": ["N", "L", "H"],
    "UI": ["N", "P", "A"],
    "VC": ["H", "L", "N"],
    "VI": ["H", "L", "N"],
    "VA": ["H", "L", "N"],
    "SC": ["H", "L", "N"],
    "SI": ["H", "L", "N"],
    "SA": ["H", "L", "N"],
}

THREAT = {
    "E": ["X", "A", "P", "U"],
}

ENVIRONMENTAL = {
    "CR": ["X", "H", "M", "L"],
    "IR": ["X", "H", "M", "L"],
    "AR": ["X", "H", "M", "L"],
    "MAV": ["X", "N", "A", "L", "P"],
    "MAC": ["X", "L", "H"],
    "MAT": ["X", "N", "P"],
    "MPR": ["X", "N", "L", "H"],
    "MUI": ["X", "N", "P", "A"],
    "MVC": ["X", "H", "L", "N"],
    "MVI": ["X", "H", "L", "N"],
    "MVA": ["X", "H", "L", "N"],
    "MSC": ["X", "H", "L", "N"],
    "MSI": ["X", "S", "H", "L", "N"],
    "MSA": ["X", "S", "H", "L", "N"],
}

SUPPLEMENTAL = {
    "S": ["X", "N", "P"],
    "AU": ["X", "N", "Y"],
    "R": ["X", "A", "U", "I"],
    "V": ["X", "D", "C"],
    "RE": ["X", "L", "M", "H"],
    "U": ["X", "Clear", "Green", "Amber", "Red"],
}


def generate_cvss(full=True, include_undefined=True):
    metrics = BASE.copy()

    if full:
        metrics.update(THREAT)
        metrics.update(ENVIRONMENTAL)
        metrics.update(SUPPLEMENTAL)

    vector = ["CVSS:4.0"]

    for metric, values in metrics.items():
        if not include_undefined:
            values = [v for v in values if v != "X"]

        value = random.choice(values)
        vector.append(f"{metric}:{value}")

    return "/".join(vector)


if __name__ == "__main__":
    count = int(input("How many CVSS vectors? "))

    for _ in range(count):
        print(generate_cvss())
