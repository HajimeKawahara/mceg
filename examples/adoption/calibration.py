"""Example numerical provider independent of MCEG."""


def correct(raw, dark):
    return raw - dark


def amplify(net, gain):
    return net * gain
