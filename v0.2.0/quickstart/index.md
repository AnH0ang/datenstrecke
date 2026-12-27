This quickstart takes you from an empty machine to a trained model in the Studio, the web app of datenstrecke. It uses the churn example, which comes with demo data.

## Before you begin

Install the following tools:

- [Docker](<https://docs.docker.com/get-docker/>), with Docker Compose 5.3 or newer
- [mise](<https://mise.jdx.dev>), which installs the remaining tools at the pinned versions
- [git](<https://git-scm.com>), to clone the repository

## Start the stack

1. Clone the repository and go to its folder:

   ```bash
   git clone https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
   ```
2. Install the tools and dependencies:

   ```bash
   mise install && just install
   ```

   The second command also writes a `.env` file with random secrets and the account of the first administrator.
3. Start every service with live reload:

   ```bash
   PORTLESS=0 just dev
   ```

   The Studio answers at `http://localhost:8080`. To use another port, set `DATENSTRECKE_PORT` in `.env`.

> [!NOTE]
>
> Without `PORTLESS=0`, the stack starts behind [portless](<https://portless.sh>) at `http://studio.<project>.localhost:1355`, so that several stacks can run side by side. The command prints the address.

## Sign in

1. Open `http://localhost:8080` in a browser.
2. Enter the values of `DATENSTRECKE_ADMIN_EMAIL` and `DATENSTRECKE_ADMIN_PASSWORD` from the `.env` file.
3. Click **Sign in**.

[![The sign-in page with a field for the email address and a field for the password](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/sign-in.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/sign-in.png>)

## Create the example project

1. On the **Projects** page, click **New project**.
2. Select **Example**, and keep **Churn** selected under **Which example**.
3. In the **Key** field, enter `churn`.

   The key is part of every address of the project and can't change later.
4. Optional: In the **Description** field, enter what the project is for.
5. Click **Create project**.

[![The New project dialog with Example and Churn selected and the key churn entered](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/new-project.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/new-project.png>)

The Studio creates the project and opens its flow on a new branch named `first-steps`. The `main` branch is read-only, so every project opens on a branch where you can start to work.

## Build the flow

The canvas shows two flows, `features` and `model`. Each one holds datasets, which are the results, and transforms, which make them. Nothing is built yet, so the datasets that the transforms write are stale: they have no snapshot that matches their definition.

1. Click **Build**.

   The Studio shows the plan before anything runs. Each line names a step, what happens to it, and why. A step is a transform with the datasets that it writes.

   [![The plan dialog, which lists the steps of the build with the action build and the reason never built](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/build-plan.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/build-plan.png>)
2. Click the button that starts the build. Its label says how much there is to build.
3. In the message that appears, click **Open run**.

The run page shows each step as it runs. The first build takes about a minute, most of it for training the model.

[![The page of a succeeded run with a timeline of its steps and the details of the selected step](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/run-detail.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/run-detail.png>)

## Look at the results

After the run succeeds, look at what it produced:

- To see the rows, the schema, and the statistics of each dataset, click **Datasets** in the sidebar, and then click `features`.
- To see the metrics and the curves of the model, click **Models**, click `churn_model`, and then click the **Evaluation** tab.
- To see which checks ran, click **Checks**.

[![The Evaluation tab of the churn\_model page with seven metrics, a ROC curve, and a calibration curve](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/model-evaluation.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/model-evaluation.png>)

## Build again

Click **Flow** in the sidebar, and then click **Build** again. The button in the plan now reads **Everything is current**, because no definition and no input file changed. This is the central promise of datenstrecke: a build does only the work that is missing.

## What's next

- See [Flows and nodes](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/flows-and-nodes/index.md>) to understand what you built.
- See [Edit a flow](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/edit-flows/index.md>) to change the example on the canvas.
- See [Review and publish a branch](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/publish/index.md>) to bring your branch to production.
- See [Quickstart on a laptop](<https://anh0ang.github.io/datenstrecke/v0.2.0/quickstart-cli/index.md>) to build the same project without a server.
- See [Example projects](<https://anh0ang.github.io/datenstrecke/v0.2.0/examples/index.md>) for a larger example that uses every feature.
