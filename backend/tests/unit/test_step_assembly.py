"""STEP assembly resolution must follow references rather than PRODUCT order."""
import pytest
from app.services.ingestion.step_assembly import parse_step_assembly


def test_out_of_order_nested_assemblies_repeated_occurrences_and_independent_products():
    text = '''ISO-10303-21; DATA;
    #3=PRODUCT('BOLT','Bolt','',());
    #2=PRODUCT('SUB','Subassembly','',());
    #1=PRODUCT('ROOT','Root assembly','',());
    #4=PRODUCT('SPARE','Independent spare','',());
    #11=PRODUCT_DEFINITION_FORMATION('','',#1);
    #12=PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE('','',#2,.MADE.);
    #13=PRODUCT_DEFINITION_FORMATION('','',#3);
    #21=PRODUCT_DEFINITION('','',#11,#99);
    #22=PRODUCT_DEFINITION('','',#12,#99);
    #23=PRODUCT_DEFINITION('','',#13,#99);
    #30=NEXT_ASSEMBLY_USAGE_OCCURRENCE('a','','',#21,#22,$);
    #31=NEXT_ASSEMBLY_USAGE_OCCURRENCE('b','','',#22,#23,$);
    #32=NEXT_ASSEMBLY_USAGE_OCCURRENCE('c','','',#22,#23,$);
    ENDSEC; END-ISO-10303-21;'''
    rows, occurrences = parse_step_assembly(text)
    assert occurrences == 3
    by_code = {r['part_number']: r for r in rows}
    assert by_code['BOLT']['quantity'] == 2
    assert by_code['BOLT']['parent_item_number'] == by_code['SUB']['item_number']
    assert by_code['SUB']['parent_item_number'] == by_code['ROOT']['item_number']
    assert by_code['BOLT']['assembly_level'] == 2
    assert by_code['SPARE']['parent_item_number'] is None


def test_products_without_occurrences_are_independent_not_assumed_children():
    rows, count = parse_step_assembly("#1=PRODUCT('A','A','',());#2=PRODUCT('B','B','',());")
    assert count == 0
    assert [r['assembly_level'] for r in rows] == [0, 0]
    assert all(r['parent_item_number'] is None for r in rows)


def test_quoted_product_names_preserve_comment_markers_and_escaped_apostrophes():
    rows, _ = parse_step_assembly(
        "#1=PRODUCT('P''','Bracket /* keep */; (right)','',());"
        "/* discard this real comment */ #2=PRODUCT('C','O''Brien','',());"
    )
    assert rows[0]['part_number'] == "P'"
    assert rows[0]['description'] == 'Bracket /* keep */; (right)'
    assert rows[1]['description'] == "O'Brien"


def test_unterminated_comment_is_rejected():
    with pytest.raises(ValueError, match='unterminated comment'):
        parse_step_assembly("#1=PRODUCT('A','A','',());/* unfinished")


@pytest.mark.parametrize('relation', [
    "#3=NEXT_ASSEMBLY_USAGE_OCCURRENCE('','','',#1,#99,$);",
    "#3=NEXT_ASSEMBLY_USAGE_OCCURRENCE('','','',#1,#2,$);#4=NEXT_ASSEMBLY_USAGE_OCCURRENCE('','','',#2,#1,$);",
])
def test_invalid_or_cyclic_assembly_references_are_rejected(relation):
    with pytest.raises(ValueError):
        parse_step_assembly("#1=PRODUCT('A','A','',());#2=PRODUCT('B','B','',());" + relation)
