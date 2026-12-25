"""Модель салмақтарын float16 түрінде сақтайды (файл екі есе кіші). Іске қосылғанда ONNX Runtime оларды
float32-ге қайтарады, сондықтан есептеу бұрынғыдай. Қолдануы: python shrink_model.py кіріс.onnx шығыс.onnx"""
import sys
import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

m = onnx.load(sys.argv[1])
g = m.graph
casts, packed = [], 0


def small(t):
    a = numpy_helper.to_array(t) if t.data_type == TensorProto.FLOAT else None
    return None if a is None or a.size < 64 or np.abs(a).max() > 65000 else a.astype(np.float16)


# Кейбір модельде салмақтар Constant түйіндерінде тұрады.
for i in reversed(range(len(g.node))):
    n = g.node[i]
    if n.op_type != 'Constant' or n.attribute[0].name != 'value' or (a := small(n.attribute[0].t)) is None:
        continue
    out = n.output[0]
    n.output[0] = out + '_f16'
    n.attribute[0].t.CopyFrom(numpy_helper.from_array(a, out + '_f16'))
    g.node.insert(i + 1, helper.make_node('Cast', [out + '_f16'], [out], to=TensorProto.FLOAT, name='unpack_' + out))
    packed += 1
for t in list(g.initializer):
    if (a := small(t)) is None:
        continue
    g.initializer.remove(t)
    g.initializer.append(numpy_helper.from_array(a, t.name + '_f16'))
    casts.append(helper.make_node('Cast', [t.name + '_f16'], [t.name], to=TensorProto.FLOAT, name='unpack_' + t.name))
    packed += 1
for i, n in enumerate(casts):
    g.node.insert(i, n)
onnx.checker.check_model(m)
onnx.save(m, sys.argv[2])
print(sys.argv[2], 'packed', packed)
