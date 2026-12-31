# datenstrecke

Runs [datenstrecke](https://github.com/AnH0ang/datenstrecke) on Kubernetes.

```bash
helm install datenstrecke ./helm --namespace datenstrecke --values values.yaml
```

The chart needs a Secret that you create first. [Deploy on Kubernetes](../apps/docs/content/docs/self-hosting/kubernetes.md) has every step, and the comments in [`values.yaml`](values.yaml) describe every value.
