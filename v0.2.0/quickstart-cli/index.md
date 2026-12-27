The engine of datenstrecke needs no server. The `datenstrecke` command reads a project folder, plans a build, and keeps the snapshots in a `.datenstrecke` folder next to your files. This quickstart creates the churn example with its demo data and builds it.

## Before you begin

Install the following tools:

- [uv](<https://docs.astral.sh/uv/>), which installs Python and the dependencies
- [git](<https://git-scm.com>), to clone the repository

## Create a project

1. Clone the repository and go to its folder:

   ```bash
   git clone https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
   ```
2. Create the churn example in a folder next to the repository:

   ```bash
   uv run datenstrecke init ../churn --template churn
   ```

   The command writes the project files and seeds `data/lake` with 5,000 synthetic customers and their events.
3. Go to the project folder:

   ```bash
   cd ../churn
   ```

## Check and plan

1. Check the project:

   ```bash
   uv run datenstrecke check
   ```

   The check validates the files, the inputs and outputs of every transform, the expressions, and the schema of every dataset. It reads no data.

   ```text
   ok     11 datasets and 8 transforms in 2 flows
   ```
2. Ask what a build would do:

   ```bash
   uv run datenstrecke plan
   ```

   Each line of the plan is one step. It shows the action, the name, the fingerprint, and the reason:

   ```text
     inline customers          62d312967632  read in place
     inline events             d95753f3e97e  read in place
     build  summarize_activity c10c7cb896ee  never built
     build  join_features      ef9965f03a3b  never built
     build  bin_recency        14895882f30d  never built
     build  rate_by_plan       be0688ed6877  never built
     build  split_customers    7bfbe9557f6e  never built
     build  train_churn        d95f4a9aea5d  never built
     build  evaluate_churn     f3d91cfc1014  never built
     build  score_customers    72872f64f6dc  never built
   ```

   A step is a transform, which writes the datasets in its outputs, or the read of a dataset from its connection. The datasets `customers` and `events` are `inline`, because the engine scans their files in place and stores no copy.

## Build

1. Build everything:

   ```bash
   uv run datenstrecke build
   ```

   The command prints one line for each step, with the number of rows that it wrote. A check that fails is listed under its step.

   ```text
     inline customers          62d312967632  read in place
     inline events             d95753f3e97e  read in place
     built  summarize_activity c10c7cb896ee  rows=4,829
     built  join_features      ef9965f03a3b  rows=5,000
     ...
   ```
2. Build again:

   ```bash
   uv run datenstrecke build
   ```

   The second build computes nothing. Every transform reuses its snapshots, because they are current, and the model is kept:

   ```text
     inline customers          62d312967632  read in place
     inline events             d95753f3e97e  read in place
     reuse  summarize_activity c10c7cb896ee  current
     reuse  join_features      ef9965f03a3b  current
     reuse  bin_recency        14895882f30d  current
     reuse  rate_by_plan       be0688ed6877  current
     reuse  split_customers    7bfbe9557f6e  current
     keep   train_churn        d95f4a9aea5d  rebuilt only on request
     reuse  evaluate_churn     f3d91cfc1014  current
     reuse  score_customers    72872f64f6dc  current
   ```
3. Look at the first rows of a dataset:

   ```bash
   uv run datenstrecke preview features
   ```

## Change something

1. Open `flows/features.yaml` in an editor and add a filter as the first op of the `join_features` transform:

   flows/features.yaml

   ```yaml
     join_features:
       type: query
       inputs: {data: customers, activity: activity}
       outputs: {data: features}
       ops:
         - filter: country = 'DE'
         - join: {with: activity, on: [customer_id], how: left}
   ```
2. Ask for the plan again:

   ```bash
   uv run datenstrecke plan
   ```

   The plan runs `join_features` again because its definition changed, and the transforms after it because a dataset that they read changed. It reuses `summarize_activity`. It keeps `train_churn`, because a model is retrained only on request:

   ```text
     inline customers          62d312967632  read in place
     inline events             d95753f3e97e  read in place
     reuse  summarize_activity c10c7cb896ee  current
     build  join_features      58934da89485  definition changed
     build  bin_recency        2f7416b407ce  upstream rebuilt: features
     build  rate_by_plan       0b13ca0a4cc5  upstream rebuilt: features
     build  split_customers    05ee6ad557ab  upstream rebuilt: features_binned
     keep   train_churn        d95f4a9aea5d  rebuilt only on request
     build  evaluate_churn     1f56183359b2  upstream rebuilt: churn_test
     build  score_customers    4f551d38fe15  upstream rebuilt: features_binned
   ```
3. Run the flow tests of the project:

   ```bash
   uv run datenstrecke test
   ```

## Send the project to a server

If you have a datenstrecke server, you can commit the folder to a branch there and build it remotely.

1. In the Studio, create a [personal token](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/tokens/index.md>) for the project.
2. Set the address of the server and the token:

   ```bash
   export DATENSTRECKE_URL=https://datenstrecke.example.com
   export DATENSTRECKE_TOKEN=dst_...
   ```
3. Commit the folder to a branch:

   ```bash
   uv run datenstrecke push my-branch -m "Keep German customers only"
   ```
4. Start the build on the server:

   ```bash
   uv run datenstrecke build --remote --env my-branch
   ```

## What's next

- See the [command-line reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/cli/index.md>) for every command and option.
- See [Projects](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/projects/index.md>) for the layout of the folder that you created.
- See [Write a Python transform](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/python-steps/index.md>) to add your own code to a flow.
- See [Example projects](<https://anh0ang.github.io/datenstrecke/v0.2.0/examples/index.md>) for a larger example that uses every feature.
