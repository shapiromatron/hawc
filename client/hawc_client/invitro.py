import pandas as pd
from requests import Response

from .client import BaseClient


class InvitroClient(BaseClient):
    """
    Client class for in-vitro requests.
    """

    def get_chemical(self, chemical_id: int) -> dict:
        """
        Retrieve a single chemical.

        Args:
            chemical_id (int): chemical ID

        Returns:
            dict: chemical data
        """
        url = f"{self.session.root_url}/in-vitro/api/chemical/{chemical_id}/"
        return self.session.get(url).json()

    def create_chemical(self, data: dict) -> dict:
        """
        Create a chemical.

        Args:
            data (dict): fields to create on the chemical. Required keys:
                study (int): id of the associated study
                name (str): name of the chemical
                cas_notes (str): notes on the CAS number
                source (str): source of the chemical
                purity (str): reported purity
                dilution_storage_notes (str): dilution and storage notes
                Optional keys include cas, dtxsid and purity_confirmed.

        Returns:
            dict: The resulting object, if create was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/chemical/"
        return self.session.post(url, data).json()

    def update_chemical(self, chemical_id: int, data: dict) -> dict:
        """
        Update an existing chemical.

        Args:
            chemical_id (int): chemical ID
            data (dict): fields to update; see `create_chemical` for the available fields

        Returns:
            dict: The resulting object, if update was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/chemical/{chemical_id}/"
        return self.session.patch(url, data).json()

    def delete_chemical(self, chemical_id: int) -> Response:
        """
        Delete a chemical.

        Args:
            chemical_id (int): chemical ID

        Returns:
            Response: The response object.
        """
        url = f"{self.session.root_url}/in-vitro/api/chemical/{chemical_id}/"
        return self.session.delete(url)

    def get_cell_type(self, cell_type_id: int) -> dict:
        """
        Retrieve a single cell type.

        Args:
            cell_type_id (int): cell type ID

        Returns:
            dict: cell type data
        """
        url = f"{self.session.root_url}/in-vitro/api/celltype/{cell_type_id}/"
        return self.session.get(url).json()

    def create_cell_type(self, data: dict) -> dict:
        """
        Create a cell type.

        Args:
            data (dict): fields to create on the cell type. Required keys:
                study (int): id of the associated study
                species (str): species
                sex (str): sex code, e.g. "m", "f", "mf", "na" or "nr"
                cell_type (str): cell type
                culture_type (str): culture type code, e.g. "im" or "pc"
                tissue (str): tissue
                source (str): source of the cells
                Optional keys include strain.

        Returns:
            dict: The resulting object, if create was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/celltype/"
        return self.session.post(url, data).json()

    def update_cell_type(self, cell_type_id: int, data: dict) -> dict:
        """
        Update an existing cell type.

        Args:
            cell_type_id (int): cell type ID
            data (dict): fields to update; see `create_cell_type` for the available fields

        Returns:
            dict: The resulting object, if update was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/celltype/{cell_type_id}/"
        return self.session.patch(url, data).json()

    def delete_cell_type(self, cell_type_id: int) -> Response:
        """
        Delete a cell type.

        Args:
            cell_type_id (int): cell type ID

        Returns:
            Response: The response object.
        """
        url = f"{self.session.root_url}/in-vitro/api/celltype/{cell_type_id}/"
        return self.session.delete(url)

    def get_experiment(self, experiment_id: int) -> dict:
        """
        Retrieve a single experiment.

        Args:
            experiment_id (int): experiment ID

        Returns:
            dict: experiment data
        """
        url = f"{self.session.root_url}/in-vitro/api/experiment/{experiment_id}/"
        return self.session.get(url).json()

    def create_experiment(self, data: dict) -> dict:
        """
        Create an experiment.

        Args:
            data (dict): fields to create on the experiment. Required keys:
                study (int): id of the associated study
                name (str): name of the experiment
                cell_type (int): id of a cell type in the same study
                transfection (str): transfection details
                serum (str): serum used
                dose_units (int): id of the dose units
                Optional keys include metabolic_activation and the positive, negative
                and vehicle control fields.

        Returns:
            dict: The resulting object, if create was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/experiment/"
        return self.session.post(url, data).json()

    def update_experiment(self, experiment_id: int, data: dict) -> dict:
        """
        Update an existing experiment.

        Args:
            experiment_id (int): experiment ID
            data (dict): fields to update; see `create_experiment` for the available fields

        Returns:
            dict: The resulting object, if update was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/experiment/{experiment_id}/"
        return self.session.patch(url, data).json()

    def delete_experiment(self, experiment_id: int) -> Response:
        """
        Delete an experiment.

        Args:
            experiment_id (int): experiment ID

        Returns:
            Response: The response object.
        """
        url = f"{self.session.root_url}/in-vitro/api/experiment/{experiment_id}/"
        return self.session.delete(url)

    def get_endpoint(self, endpoint_id: int) -> dict:
        """
        Retrieve a single endpoint.

        Args:
            endpoint_id (int): endpoint ID

        Returns:
            dict: endpoint data
        """
        url = f"{self.session.root_url}/in-vitro/api/endpoint/{endpoint_id}/"
        return self.session.get(url).json()

    def create_endpoint(self, data: dict) -> dict:
        """
        Create an endpoint.

        Args:
            data (dict): fields to create on the endpoint. Required keys:
                experiment (int): id of the associated experiment
                chemical (int): id of a chemical in the same study
                name (str): name of the endpoint
                assay_type (str): assay type
                short_description (str): short description of the assay
                effect (str): effect measured
                Optional keys include category, effects (list of effect tag names),
                NOEL and LOEL (dose group index, or -999 if none), and:
                groups (list[dict]): dose groups, numbered by their order in the
                    list starting at zero; e.g. {"dose": 10, "n": 3, "response": 98}
                benchmarks (list[dict]): e.g. {"benchmark": "IC50", "value": 15.0}
                When updating, supplying groups or benchmarks replaces the existing ones.

        Returns:
            dict: The resulting object, if create was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/endpoint/"
        return self.session.post(url, data).json()

    def update_endpoint(self, endpoint_id: int, data: dict) -> dict:
        """
        Update an existing endpoint.

        Args:
            endpoint_id (int): endpoint ID
            data (dict): fields to update; see `create_endpoint` for the available fields

        Returns:
            dict: The resulting object, if update was successful
        """
        url = f"{self.session.root_url}/in-vitro/api/endpoint/{endpoint_id}/"
        return self.session.patch(url, data).json()

    def delete_endpoint(self, endpoint_id: int) -> Response:
        """
        Delete an endpoint.

        Args:
            endpoint_id (int): endpoint ID

        Returns:
            Response: The response object.
        """
        url = f"{self.session.root_url}/in-vitro/api/endpoint/{endpoint_id}/"
        return self.session.delete(url)

    def data(self, assessment_id: int) -> pd.DataFrame:
        """
        Retrieves in-vitro data for the given assessment.

        Args:
            assessment_id (int): Assessment ID

        Returns:
            pd.DataFrame: In-vitro data
        """
        url = f"{self.session.root_url}/in-vitro/api/assessment/{assessment_id}/full-export/"
        response_json = self.session.get(url).json()
        return pd.DataFrame(response_json)
