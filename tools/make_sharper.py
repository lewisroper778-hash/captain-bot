"""Real-ESRGAN's small general model, from its official checkpoint to ONNX, without needing PyTorch. BSD 3-Clause, Copyright (c) 2021 Xintao Wang."""
import collections, io, pickle, sys, zipfile
import numpy as np, onnx
from onnx import TensorProto as T, helper as h, numpy_helper as nh
KINDS={"FloatStorage":np.float32,"HalfStorage":np.float16,"LongStorage":np.int64}
class Kind:
    def __init__(self,name): self.name=name
class Safe(pickle.Unpickler):
    """Only what a plain checkpoint needs. Anything else in the file is refused."""
    def __init__(self,data,z,root): super().__init__(io.BytesIO(data)); self.z,self.root=z,root
    def find_class(self,module,name):
        if (module,name)==("collections","OrderedDict"): return collections.OrderedDict
        if (module,name)==("torch._utils","_rebuild_tensor_v2"): return lambda st,off,size,stride,*_: np.lib.stride_tricks.as_strided(st[off:],size,[s*st.itemsize for s in stride]).copy()
        if module=="torch" and name in KINDS: return Kind(name)
        raise pickle.UnpicklingError(f"{module}.{name}")
    def persistent_load(self,pid):
        _,kind,key,_,_=pid; return np.frombuffer(self.z.read(f"{self.root}/data/{key}"),KINDS[kind.name])
def load(path):
    z=zipfile.ZipFile(path); pkl=next(n for n in z.namelist() if n.endswith("/data.pkl")); d=Safe(z.read(pkl),z,pkl.split("/")[0]).load(); return d.get("params_ema") or d.get("params") or d
a,b=load(sys.argv[1]),load(sys.argv[2]); share=float(sys.argv[3])
w={k:(share*a[k]+(1-share)*b[k]).astype(np.float32) for k in a}
nodes,inits,x=[],[],"image"
n=max(int(k.split(".")[1]) for k in w)
for i in range(n+1):
    if f"body.{i}.bias" in w:
        inits+=[nh.from_array(w[f"body.{i}.weight"],f"w{i}"),nh.from_array(w[f"body.{i}.bias"],f"b{i}")]
        nodes.append(h.make_node("Conv",[x,f"w{i}",f"b{i}"],[f"x{i}"],kernel_shape=[3,3],pads=[1,1,1,1]))
    else:
        inits.append(nh.from_array(w[f"body.{i}.weight"].reshape(-1,1,1),f"p{i}")); nodes.append(h.make_node("PRelu",[x,f"p{i}"],[f"x{i}"]))
    x=f"x{i}"
nodes.append(h.make_node("DepthToSpace",[x],["big"],blocksize=4,mode="CRD"))
inits.append(nh.from_array(np.array([1,1,4,4],np.float32),"scale")); nodes.append(h.make_node("Resize",["image","","scale"],["near"],mode="nearest",coordinate_transformation_mode="asymmetric",nearest_mode="floor"))
nodes.append(h.make_node("Add",["big","near"],["out"]))
g=h.make_graph(nodes,"realesr-general-x4v3",[h.make_tensor_value_info("image",T.FLOAT,[1,3,"h","w"])],[h.make_tensor_value_info("out",T.FLOAT,[1,3,"H","W"])],inits)
m=h.make_model(g,opset_imports=[h.make_opsetid("",17)],ir_version=9,producer_name="captain-bot"); m.doc_string="Real-ESRGAN realesr-general-x4v3. BSD 3-Clause, Copyright (c) 2021 Xintao Wang"
onnx.checker.check_model(m); onnx.save(m,sys.argv[4]); print(n+1,"layers",sum(v.size for v in w.values()),"numbers")
