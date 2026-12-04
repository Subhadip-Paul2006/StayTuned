import pytest
from scripts.accuracy_stabilization import LABELS, evaluate


@pytest.mark.asyncio
@pytest.mark.parametrize('row',LABELS,ids=lambda row:row['id'])
async def test_independent_category_and_status_evidence(row):
    result=await evaluate(row)
    assert result['actual']==result['expected'],result
    assert not result['category_mismatch'],result
