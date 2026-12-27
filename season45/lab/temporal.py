"""Three-time Gaussian denoising lab. No pretrained model or video diffusion benchmark."""
import numpy as np

def trial():
    rng=np.random.default_rng(45)
    def tracks(n):
        intercept=rng.normal(size=(n,1))
        speed=rng.normal(scale=.3,size=(n,1))
        return intercept+speed*np.array([-1,0,1])+rng.normal(scale=.04,size=(n,3))
    train=tracks(4096)
    clean=tracks(1024)
    noisy=np.sqrt(.6)*clean+np.sqrt(.4)*rng.normal(size=clean.shape)
    cov=np.cov(train,rowvar=False)
    def score(c):
        # Least squares estimate of clean positions under independent Gaussian noise.
        k=np.linalg.solve(.6*c+.4*np.eye(3),np.sqrt(.6)*c)
        err=(noisy@k-clean)**2
        return dict(center_mse=round(float(err[:,1].mean()),6),weights=k[:,1].round(5).tolist())
    return dict(train=len(train),test=len(clean),seed=45,shared=score(cov),
                alone=score(np.diag(cov.diagonal())),task='合成三时刻坐标的一步线性去噪，非视频模型推理')

if __name__=='__main__':
    print(trial())
