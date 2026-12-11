import AST_tools
import transformers

import sys
import copy
import random

from lark import ParseTree, Token, Tree

# cmp definitions
cmps = ["==", "<=", "<", ">=", ">"]
cmp_tokens = {
            "==": Token("CMP_EQ_TOK", "=="),
            "<=": Token("CMP_LEQ_TOK", "<="),
            "<": Token("CMP_LT_TOK", "<"),
            ">=": Token("CMP_GEQ_TOK", ">="),
            ">": Token("CMP_GT_TOK", ">")
            }

# random drawing of mutations

def draw(candidates: list, max_mutants: int) -> list:
    """
    Draws max_mutants of the given candidates for mutations uniformly at random. The drawn candidates keep their order.

    :param candidates: candidates for mutations
    :param max_mutants: maximum number of candidates to be drawn, -1 for all candidates
    :return: list of drawn candidates
    """

    if(max_mutants == -1 or max_mutants >= len(candidates)):
        return candidates

    return [candidates[i] for i in sorted(random.sample(range(len(candidates)), max_mutants))]

# attribute changing operators

def change_event(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation the event in one transition is changed.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    for edge in tree.find_data("edge_declaration"):
        
        old_event = edge.children[8]

        for event in [event.children[2] for event in tree.find_data("event_declaration")]:
            # skip mutation if new event is old event
            if (event == old_event):
                continue
            candidates.append((edge, old_event, event))

    mutations = []

    for edge, old_event, event in draw(candidates, max_mutants):
        # exchange event
        altered_edge = AST_tools.exchange_node(edge, old_event, event)
        # exchange transition
        mutations.append(AST_tools.exchange_node(tree, edge, altered_edge))

    return mutations

def change_constraint_cmp(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one comparator of one clock expression in one guard or invariant is changed. Invariants of initial locations are left unchanged, because a changed comparator can make them false at time 0.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    initial_attribute = next(tree.find_data("initial_attribute"))

    for edge_or_location in tree.find_pred(lambda t: t.data == "edge_declaration" or t.data == "location_declaration"):
        if (edge_or_location.data == "edge_declaration"):
            constraints = edge_or_location.find_data("provided_attribute")
        else:
            # skip initial locations, whose invariant must hold at time 0
            if AST_tools.contains_child_node(edge_or_location, initial_attribute):
                continue
            constraints = edge_or_location.find_data("invariant_attribute")

        for constraint in constraints:

            for expr in AST_tools.get_all_clock_exprs(tree, constraint):

                # new comparator can not be old comparator       
                old_cmp = next(expr.scan_values(lambda t: t in cmps))
                cmp_options = cmps.copy()
                cmp_options.remove(old_cmp)

                # define old comparator node
                old_cmp_node = cmp_tokens[old_cmp]

                for cmp in cmp_options:
                    candidates.append((edge_or_location, constraint, expr, old_cmp_node, cmp))
                
    mutations = []

    for edge_or_location, constraint, expr, old_cmp_node, cmp in draw(candidates, max_mutants):

        # change node
        altered_expr = AST_tools.exchange_node(expr, old_cmp_node, cmp_tokens[cmp])
        altered_constraint = AST_tools.exchange_node(constraint, expr, altered_expr)
        altered_edge_or_location = AST_tools.exchange_node(edge_or_location, constraint, altered_constraint)

        mutations.append(AST_tools.exchange_node(tree, edge_or_location, altered_edge_or_location))

    return mutations

def change_constraint_clock(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation, one clock in one clock constraint is exchanged for another.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    for edge_or_location in tree.find_pred(lambda t: t.data == "edge_declaration" or t.data == "location_declaration"):
        if (edge_or_location.data == "edge_declaration"):
            constraints = edge_or_location.find_data("provided_attribute")
        else:
            constraints = edge_or_location.find_data("invariant_attribute")

        for constraint in constraints:
            for expr in AST_tools.get_all_clock_exprs(tree, constraint):
                for clock in AST_tools.get_all_clocks(tree):

                    def add_mutation_with_exchanged_clock(idx_in_expr: int, idx_in_term: int) -> None:

                        # skip mutation if element to exchange with clock is not a clock
                        if(not AST_tools.is_clock_expr(tree, expr.children[idx_in_expr].children[idx_in_term])): 
                            return
                        
                        old_clock = expr.children[idx_in_expr].children[idx_in_term] 

                        # also consider clocks of form x in addition to x[0]
                        is_same_clock_without_index = (isinstance(old_clock, Tree) and len(old_clock.children) == 1 and clock.children[0] == old_clock.children[0])
                        # skip mutation if element to exchange with clock is same clock
                        if(clock == old_clock or is_same_clock_without_index):
                            return

                        candidates.append((edge_or_location, constraint, expr, clock, idx_in_expr, idx_in_term))

                    # exchange clock in left part of clock expression (if it is a clock)
                    add_mutation_with_exchanged_clock(0, 0)
                    # exchange clock in right part of clock expression (if it is a clock)
                    add_mutation_with_exchanged_clock(2, 0)
                    # for expressions of form x - y == 0: exchange second element in left part of clock expression (if it is a clock)
                    if(1 < len(expr.children[0].children)):
                        add_mutation_with_exchanged_clock(0, 2)
                    # for expressions of form 0 == x - y: exchange second element in right part of clock expression (if it is a clock)
                    if(1 < len(expr.children[2].children)):
                        add_mutation_with_exchanged_clock(2, 2)
                    

    mutations = []

    for edge_or_location, constraint, expr, clock, idx_in_expr, idx_in_term in draw(candidates, max_mutants):
        # exchange clock
        altered_expr = copy.deepcopy(expr)
        altered_expr.children[idx_in_expr].children[idx_in_term] = clock 
        # exchange expression
        altered_constraint = AST_tools.exchange_node(constraint, expr, altered_expr)
        altered_edge_or_location = AST_tools.exchange_node(edge_or_location, constraint, altered_constraint)
        mutations.append(AST_tools.exchange_node(tree, edge_or_location, altered_edge_or_location))

    return mutations

def decrease_or_increase_constraint_constant(tree: ParseTree, decrease_constant: bool, value: int, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation the constant in one clock constraint is decreased or increased by given value.

    :param tree: AST of TA to be mutated
    :param decrease_constant: Method decreases constant iff True, increases otherwise.
    :param value: value to decrease/increase constant by
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    for edge_or_location in tree.find_pred(lambda t: t.data == "edge_declaration" or t.data == "location_declaration"):
        if (edge_or_location.data == "edge_declaration"):
            constraints = edge_or_location.find_data("provided_attribute")
        else:
            constraints = edge_or_location.find_data("invariant_attribute")

        for constraint in constraints:
            
            for expr in AST_tools.get_all_clock_exprs(tree, constraint):

                # check whether first or second compared value is constant
                for clock_declaration in tree.find_data("clock_declaration"):
                    if(AST_tools.contains_child_node(expr.children[0], clock_declaration.children[4])):
                        old_constant_node = expr.children[2]
                    elif(AST_tools.contains_child_node(expr.children[2], clock_declaration.children[4])):
                        old_constant_node = expr.children[0]
                candidates.append((edge_or_location, constraint, expr, old_constant_node))

    mutations = []

    for edge_or_location, constraint, expr, old_constant_node in draw(candidates, max_mutants):

        # define new constant node
        op_node = Tree(Token('RULE', 'op'), [Token('OP_SUB_TOK', '-')]) if decrease_constant else Tree(Token('RULE', 'op'), [Token('OP_ADD_TOK', '+')])
        one_node = Tree(Token('RULE', 'int_term'), [Token('SIGNED_INT', value)])
        new_constant_node = Tree(Token('RULE', 'int_term'), [old_constant_node, op_node, one_node])

        # change node
        altered_expr = AST_tools.exchange_node(expr, old_constant_node, new_constant_node)
        altered_constraint = AST_tools.exchange_node(constraint, expr, altered_expr)
        altered_edge_or_location = AST_tools.exchange_node(edge_or_location, constraint, altered_constraint)

        mutations.append(AST_tools.exchange_node(tree, edge_or_location, altered_edge_or_location))

    return mutations

def invert_reset(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA.
    For each mutation, the occurrence of one clock in the set of reset clocks of one guard is flipped (added if non-existent, removed if existent).
    Only considers resets to 0.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    for edge in tree.find_data("edge_declaration"):

        non_reset_clocks = AST_tools.get_all_clocks(tree)

        # replace reset with nop if clock is reset by transition, add clock to non_reset_clocks otherwise
        for do_attribute in edge.find_data("do_attribute"):
            for assignment in do_attribute.find_pred(lambda t: t.data == "int_assignment" or t.data == "clock_assignment"):
                for clock in AST_tools.get_all_clocks(tree):
                    # also consider resets of form x = 0 in addition to x[0] = 0
                    is_same_clock_without_index = (isinstance(assignment.children[0], Tree) and len(assignment.children[0].children) == 1 and clock.children[0] == assignment.children[0].children[0])
                    if(clock == assignment.children[0] or is_same_clock_without_index):
                        non_reset_clocks.remove(clock)
                        candidates.append((edge, assignment, None))

        # add reset to attributes list if clock is not reset by transition
        for clock in non_reset_clocks:
            candidates.append((edge, None, clock))

    mutations = []

    for edge, assignment, clock in draw(candidates, max_mutants):

        # replace reset with nop
        if(assignment is not None):
            nop = Tree(Token('RULE', 'nop'), [Token('NOP_TOK', 'nop')])
            altered_edge = AST_tools.exchange_node(edge, assignment, nop)
            mutations.append(AST_tools.exchange_node(tree, edge, altered_edge))
            continue

        # add attribute list if edge declaration does not already have one
        if(10 > len(edge.children)):
            attributes = Tree(Token('RULE', 'attributes'), 
                              [Token('LEFT_BRACE_TOK', '{'), Token('RIGHT_BRACE_TOK', '}')])
            edge.children.append(attributes)

        # define new reset
        new_reset = Tree(Token('RULE', 'do_attribute'),
                         [Token('DO_TOK', 'do'),
                          Token('COLON_TOK', ':'), 
                          Tree(Token('RULE', 'stmt'),
                               [Tree(Token('RULE', 'clock_assignment'),
                                     [clock,
                                      Token('ASSIGNMENT_TOK', '='),
                                      Tree(Token('RULE', 'int_term'),
                                           [Token('SIGNED_INT', '0')])])])])
        colon = Token('COLON_TOK', ':')

        # define new edge
        altered_edge = copy.deepcopy(edge)
        # add colon after new reset if attributes list was nonempty before
        if (altered_edge.children[9].children[1] != Token('RIGHT_BRACE_TOK', '}')):
            altered_edge.children[9].children.insert(1, colon)
        # add new reset
        altered_edge.children[9].children.insert(1, new_reset)
        mutations.append(AST_tools.exchange_node(tree, edge, altered_edge))

    return mutations

def invert_urgent_or_committed_location(tree: ParseTree, invert_committed: bool, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation the urgent or committed attribute of one location is flipped (added if non-existent, removed if existent).

    :param tree: AST of TA to be mutated
    :param invert_committed: Method turns location committed iff True, urgent otherwise.
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    mutations = []

    if(invert_committed):
        attribute = Tree(Token('RULE', 'committed_attribute'),
                         [Token('COMMITTED_TOK', 'committed'), Token('COLON_TOK', ':')])
    else:
        attribute = Tree(Token('RULE', 'urgent_attribute'),
                         [Token('URGENT_TOK', 'urgent'), Token('COLON_TOK', ':')])    

    for location in draw(list(tree.find_data("location_declaration")), max_mutants):
        # remove attribute if it already is urgent/committed
        if(AST_tools.contains_child_node(location, attribute)):
            altered_location = copy.deepcopy(location)

            idx = altered_location.children[5].children.index(attribute)

            # remove preceding and succeeding colons if necessary
            if(idx > 1):
                altered_location.children[5].children.pop(idx - 1)
                idx = idx - 1
            elif(idx < len(altered_location.children[5].children) - 2):
                altered_location.children[5].children.pop(idx + 1)

            # remove attribute
            altered_location = AST_tools.remove_node(altered_location, attribute)
            mutations.append(AST_tools.exchange_node(tree, location, altered_location))
            continue

        # add attribute list if location declaration does not already have one
        if(6 > len(location.children)):
            attributes = Tree(Token('RULE', 'attributes'), 
                              [Token('LEFT_BRACE_TOK', '{'), Token('RIGHT_BRACE_TOK', '}')])
            location.children.append(attributes)

        colon = Token('COLON_TOK', ':')

        # define new location
        altered_location = copy.deepcopy(location)
        # add colon after new attribute if attributes list was nonempty before
        if (altered_location.children[5].children[1] != Token('RIGHT_BRACE_TOK', '}')):
            altered_location.children[5].children.insert(1, colon)
        # add new attribute
        altered_location.children[5].children.insert(1, attribute)
        mutations.append(AST_tools.exchange_node(tree, location, altered_location))

    return mutations

def negate_guard(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one transition is replaced by a set of transitions representing the negated guard. E.g. for a transition with guard c_1 && c_2 && c_3 three transitions with guards !c_1, !c_2 and !c_3 are added. Event, reset clocks, source and target location of the  transitions stay the same. Integer expressions are ignored.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    # transform equals comparator before negation since neq comparator is not allowed in clock expressions
    transformed_tree = transformers.BreakUpEquals().transform(tree)
    # combine multiple guards of one transition into one guard
    transformed_tree = transformers.CombineGuards().transform(transformed_tree)

    candidates = []

    for edge in transformed_tree.find_data("edge_declaration"):
        for guard in edge.find_data("provided_attribute"):

            atomic_expressions = list(guard.find_data("predicate_expr"))
            atomic_expressions.extend(guard.find_data("clock_expr"))

            clock_expressions = AST_tools.get_all_clock_exprs(tree, guard)
            if(len(clock_expressions) == 0):
                continue

            # find int term expressions since they are not negated by operator
            int_term_expressions = [expr for expr in atomic_expressions if expr not in clock_expressions]
            # find atomic expressions that consist of a single int term since they are not negated by operator either
            is_single_int_term = lambda e: isinstance(e, Tree) and 0 == len(list(e.scan_values(lambda t: t in cmps)))
            single_int_terms = filter(is_single_int_term, guard.children[2].children)
            
            # define non-negated part of guard with int term expressions and single int terms
            int_term_part_of_guard = []
            for int_term in int_term_expressions:
                int_term_part_of_guard.append(Token('LOGICAL_AND_TOK', '&&'))
                int_term_part_of_guard.append(Tree(Token('RULE', 'atomic_expr'), [int_term]))
            for int_term in single_int_terms:
                int_term_part_of_guard.append(Token('LOGICAL_AND_TOK', '&&'))
                int_term_part_of_guard.append(int_term)
            candidates.append((edge, guard, clock_expressions, int_term_part_of_guard))

    mutations = []

    for edge, guard, clock_expressions, int_term_part_of_guard in draw(candidates, max_mutants):

        # remove original transition
        mutation = AST_tools.remove_node(transformed_tree, edge)

        for expr in clock_expressions:
            
            def negate_expr(expr: ParseTree) -> ParseTree:
                old_cmp = next(expr.scan_values(lambda t: t in cmps))

                match old_cmp:
                    case "<=":
                        return Tree(Token('RULE', 'atomic_expr'), [AST_tools.exchange_node(expr, cmp_tokens[old_cmp], Token("CMP_GT_TOK", ">"))])
                    case "<":
                        return Tree(Token('RULE', 'atomic_expr'), [AST_tools.exchange_node(expr, cmp_tokens[old_cmp], Token("CMP_GEQ_TOK", ">="))])
                    case ">=":
                        return Tree(Token('RULE', 'atomic_expr'), [AST_tools.exchange_node(expr, cmp_tokens[old_cmp], Token("CMP_LT_TOK", "<"))])
                    case ">":
                        return Tree(Token('RULE', 'atomic_expr'), [AST_tools.exchange_node(expr, cmp_tokens[old_cmp], Token("CMP_LEQ_TOK", "<="))])
                    # there should be no equals comparators left after transformation
                    case _: 
                        raise ValueError(f"Unknown cmp {old_cmp}")
            
            # concatenate negated and non-negated part of guard
            all_atomic_expressions = []
            all_atomic_expressions.append(negate_expr(expr))
            all_atomic_expressions.extend(int_term_part_of_guard)
            
            # define new guard
            new_guard = Tree(Token('RULE', 'provided_attribute'),
                             [Token('PROVIDED_TOK', 'provided'),
                              Token('COLON_TOK', ':'),
                              Tree(Token('RULE', 'expr'), all_atomic_expressions)])

            # exchange node                
            new_edge = AST_tools.exchange_node(edge, guard, new_guard)

            # add new edge with negated atomic expression
            mutation.children.append(Token('NEWLINE_TOK', '\n\n'))
            mutation.children.append(new_edge)
        
        mutations.append(mutation)

    return mutations

# structure changing operators

def add_location(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA by adding a sink location.
    For each mutation, one transition of the TA is redirected to the new location.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    # find fresh location id non-existent in original TA
    new_location_id = Tree(Token('RULE', 'id'), [Token('__ANON_0', 'new_loc')])
    for i in range(sys.maxsize):
        if(not AST_tools.contains_child_node(tree, new_location_id)):
            break
        new_location_id = Tree(Token('RULE', 'id'), [Token('__ANON_0', f'new_loc_{i}')])

    for process in tree.find_data("process_declaration"):

        process_id = process.children[2]
        # attribute list for new location is empty
        attributes = Tree(Token('RULE', 'attributes'), 
                          [Token('LEFT_BRACE_TOK', '{'), Token('RIGHT_BRACE_TOK', '}')])

        # define new location
        new_location = Tree(Token('RULE', 'location_declaration'),
                            [Token('LOCATION_TOK', 'location'),
                             Token('COLON_TOK', ':'), 
                             process_id, 
                             Token('COLON_TOK', ':'), 
                             new_location_id, 
                             attributes])
        
        # add new location 
        mutation = copy.deepcopy(tree)
        new_location_index = mutation.children.index(process) + 1
        mutation.children.insert(new_location_index, Token('NEWLINE_TOK', '\n\n'))
        mutation.children.insert(new_location_index + 1, new_location)
        mutation.children.insert(new_location_index + 2, Token('NEWLINE_TOK', '\n'))

        # redirect transitions belonging to same process
        for edge in tree.find_pred(lambda t: t.data == "edge_declaration" and t.children[2] == process_id):
            candidates.append((mutation, edge))

    mutations = []

    for mutation, edge in draw(candidates, max_mutants):

        altered_edge = copy.deepcopy(edge)
        altered_edge.children[6] = new_location_id

        mutations.append(AST_tools.exchange_node(mutation, edge, altered_edge))

    return mutations

def add_transition(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA.
    For each mutation, the first declared transition of the TA is cloned and its source and target location are changed to two different locations (both in the same process).

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    # find fresh event id non-existent in original TA
    dummy_event_id = Tree(Token('RULE', 'id'), [Token('__ANON_0', 'dummy')])
    for i in range(sys.maxsize):
        if(not AST_tools.contains_child_node(tree, dummy_event_id)):
            break
        dummy_event_id = Tree(Token('RULE', 'id'), [Token('__ANON_0', f'dummy_{i}')])

    # add dummy event declaration to tree
    tree_with_dummy_event = copy.deepcopy(tree)
    dummy_idx = tree_with_dummy_event.children.index(next(tree.find_data("event_declaration")))
    dummy_event = Tree(Token('RULE', 'event_declaration'), 
                       [Token('EVENT_TOK', 'event'), Token('COLON_TOK', ':'), dummy_event_id])
    tree_with_dummy_event.children.insert(dummy_idx, Token('NEWLINE_TOK', '\n'))
    tree_with_dummy_event.children.insert(dummy_idx, dummy_event)

    for process in tree.find_data("process_declaration"):

        process_id = process.children[2]

        # choose source and target location belonging to same process
        locations = [location.children[4] for location in tree.find_data("location_declaration") if location.children[2] == process_id]

        for source_location in locations:
            for target_location in locations:

                # skip this mutation if there already is a transition with same source and target location
                if(0 < len([edge for edge in tree.find_data("edge_declaration") if edge.children[2] == process_id and edge.children[4] == source_location and edge.children[6] == target_location])):
                    continue

                candidates.append((process_id, source_location, target_location))

    mutations = []

    for process_id, source_location, target_location in draw(candidates, max_mutants):

        # find transition to be cloned (first transition)
        new_edge = copy.deepcopy(next(tree.find_data("edge_declaration")))
        
        # exchange source and target location as well as event
        new_edge.children[2] = process_id
        new_edge.children[4] = source_location
        new_edge.children[6] = target_location
        new_edge.children[8] = dummy_event_id

        # add transition    
        mutation = copy.deepcopy(tree_with_dummy_event)
        mutation.children.append(Token('NEWLINE_TOK', '\n\n'))
        mutation.children.append(new_edge)

        mutations.append(mutation)

    return mutations

def change_transition_source_or_target(tree: ParseTree, change_source: bool, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation the source or target location of one transition is changed to a different location in the same process.

    :param tree: AST of TA to be mutated
    :param change_source: Method changes source location of transition iff True, target location otherwise.
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    candidates = []

    for edge in tree.find_data("edge_declaration"):

        process_id = edge.children[2]
        source_location_id = edge.children[4]
        target_location_id = edge.children[6]

        # find new source or target location
        new_location_options = [location.children[4] for location in tree.find_data("location_declaration") if location.children[2] == process_id]
        new_location_options.remove(source_location_id if change_source else target_location_id)
            
        for location in new_location_options:
            candidates.append((edge, location))

    mutations = []

    for edge, location in draw(candidates, max_mutants):
        # change transition
        altered_edge = copy.deepcopy(edge)
        old_location_idx = 4 if change_source else 6
        altered_edge.children[old_location_idx] = location
        mutations.append(AST_tools.exchange_node(tree, edge, altered_edge))

    return mutations

def remove_location(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one location is removed.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    mutations = []

    # find non-initial locations
    locations = list(tree.find_data("location_declaration"))
    initial_attribute = next(tree.find_data("initial_attribute"))
    locations = [location for location in locations if not AST_tools.contains_child_node(location, initial_attribute)]

    for location in draw(locations, max_mutants):
        process_id = location.children[2]
        location_id = location.children[4]

        # find all transitions going into or out of location
        edges_to_be_removed = [edge for edge in tree.find_data("edge_declaration") if edge.children[2] == process_id and (edge.children[4] == location_id or edge.children[6] == location_id)]

        # remove location and transitions belonging to it
        mutation = AST_tools.remove_node(tree, location)
        for edge in edges_to_be_removed:
            mutation = AST_tools.remove_node(mutation, edge)
        mutations.append(mutation)

    return mutations

def remove_transition(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one transition is removed.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutated ASTs
    """

    mutations = []

    for edge in draw(list(tree.find_data("edge_declaration")), max_mutants):
        # remove transition
        mutations.append(AST_tools.remove_node(tree, edge))

    return mutations

# synchronisation changing operators

def add_sync(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one synchronisation is added.
    Number of sync constraints in one synchronistion is at least two and at most the number of processes in the TA.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, not supported for network operators yet: any value other than -1 creates no mutations
    :return: list of mutated ASTs
    """

    # a maximum number of mutations is not supported for network operators yet
    if(max_mutants != -1):
        print("add_sync: a maximum number of mutations is not supported for network operators yet, so no mutations are created.")
        return []

    mutations = []

    # find every process
    processes = [process.children[2] for process in tree.find_data("process_declaration")]

    # find every possible sync_constraint
    sync_constraints = []
    for process in processes:
        for event in [event.children[2] for event in tree.find_data("event_declaration")]:
            new_sync_constraint = Tree(Token('RULE', 'sync_constraint'), 
                                       [process, Token('AT_TOK', '@'), event])
            sync_constraints.append(new_sync_constraint)

    while(len(processes) > 0):

        process = processes.pop(0)
        # get all sync constraints containing process
        sync_constraints_for_process = [sync_constraint for sync_constraint in sync_constraints if sync_constraint.children[0] == process]

        def add_sync_helper(sync_constraints_already_in_declaration: list[Tree | Token], remaining_processes: list[Tree | Token]) -> None:

            remaining_processes = copy.deepcopy(remaining_processes)
            while(len(remaining_processes) > 0):

                process = remaining_processes.pop(0)
                # get all sync constraints containing process
                sync_constraints_for_process = [sync_constraint for sync_constraint in sync_constraints if sync_constraint.children[0] == process]

                for new_sync_constraint in sync_constraints_for_process:

                    mutation = copy.deepcopy(tree)

                    # add new sync constraint
                    new_sync_constraints = sync_constraints_already_in_declaration + [Token('COLON_TOK', ':'), new_sync_constraint]
                    # define new sync declaration
                    new_sync_declaration = Tree(Token('RULE', 'sync_declaration'), 
                                                [Token('SYNC_TOK', 'sync'), 
                                                Token('COLON_TOK', ':'), 
                                                Tree(Token('RULE', 'sync_constraints'), 
                                                    new_sync_constraints)])
                    
                    # skip mutation if original TA already constains this exact sync declaration
                    if(not AST_tools.contains_child_node(tree, new_sync_declaration)):
                        # add new sync declaration
                        mutation.children.append(new_sync_declaration)
                        mutations.append(mutation)
                    
                    add_sync_helper(new_sync_constraints, remaining_processes)

        for sync_constraint in sync_constraints_for_process:
            add_sync_helper([sync_constraint], processes)

    return mutations

def add_sync_constraint(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one sync constraint is added to an already existing synchronisation.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, not supported for network operators yet: any value other than -1 creates no mutations
    :return: list of mutated ASTs
    """

    # a maximum number of mutations is not supported for network operators yet
    if(max_mutants != -1):
        print("add_sync_constraint: a maximum number of mutations is not supported for network operators yet, so no mutations are created.")
        return []
    
    # move all sync declarations to the end of system declaration to avoid references to undeclared processes or events
    transformed_tree = transformers.MoveSyncsToEnd().transform(tree)

    mutations = []

    # find every possible sync_constraint
    sync_constraints = []
    for process in [process.children[2] for process in transformed_tree.find_data("process_declaration")]:
        for event in [event.children[2] for event in transformed_tree.find_data("event_declaration")]:
            new_sync_constraint = Tree(Token('RULE', 'sync_constraint'), 
                                       [process, Token('AT_TOK', '@'), event])
            sync_constraints.append(new_sync_constraint)

    for sync in transformed_tree.find_data("sync_declaration"):
        for sync_constraint in sync_constraints:

            # skip sync constraint if its process is already appearing in sycnhronisation
            if(AST_tools.contains_child_node(sync, sync_constraint.children[0])):
                continue

            new_sync = copy.deepcopy(sync)

            new_sync.children[2].children.append(Token('COLON_TOK', ':'))
            new_sync.children[2].children.append(sync_constraint)

            mutations.append(AST_tools.exchange_node(transformed_tree, sync, new_sync))

    return mutations

def change_sync_event(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one event in one synchronisation is changed.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, not supported for network operators yet: any value other than -1 creates no mutations
    :return: list of mutated ASTs
    """

    # a maximum number of mutations is not supported for network operators yet
    if(max_mutants != -1):
        print("change_sync_event: a maximum number of mutations is not supported for network operators yet, so no mutations are created.")
        return []

    mutations = []

    for sync in tree.find_data("sync_declaration"):

        for sync_constraint in sync.find_data("sync_constraint"):

            old_event = sync_constraint.children[2]

            for event in [event.children[2] for event in tree.find_data("event_declaration")]:
                # skip mutation if new event is old event
                if (event == old_event):
                    continue
                # exchange event
                altered_sync_constraint = AST_tools.exchange_node(sync_constraint, old_event, event)
                altered_sync = AST_tools.exchange_node(sync, sync_constraint, altered_sync_constraint)
                # exchange synchronisation
                mutations.append(AST_tools.exchange_node(tree, sync, altered_sync))

    return mutations

def invert_sync_weakness(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation the weakness of one sync constraint is flipped (added if non-existent, removed if existent).

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, not supported for network operators yet: any value other than -1 creates no mutations
    :return: list of mutated ASTs
    """

    # a maximum number of mutations is not supported for network operators yet
    if(max_mutants != -1):
        print("invert_sync_weakness: a maximum number of mutations is not supported for network operators yet, so no mutations are created.")
        return []

    mutations = []

    for sync in tree.find_data("sync_declaration"):
        
        # skip colons
        for i in range(0, len(sync.children[2].children), 2):
            altered_sync = copy.deepcopy(sync)
            weakness_op = Token('QUESTION_MARK_TOK', '?')

            # remove or add weakness operator
            if(3 == len(altered_sync.children[2].children[i].children)): 
                altered_sync.children[2].children[i].children.append(weakness_op) 
            else: 
                altered_sync.children[2].children[i].children.pop(3) 

            # exchange node
            mutations.append(AST_tools.exchange_node(tree, sync, altered_sync))

    return mutations

def remove_sync(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one synchronisation is removed.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, not supported for network operators yet: any value other than -1 creates no mutations
    :return: list of mutated ASTs
    """

    # a maximum number of mutations is not supported for network operators yet
    if(max_mutants != -1):
        print("remove_sync: a maximum number of mutations is not supported for network operators yet, so no mutations are created.")
        return []

    mutations = []

    for sync in tree.find_data("sync_declaration"):
        # remove sync
        mutations.append(AST_tools.remove_node(tree, sync))

    return mutations

def remove_sync_constraint(tree: ParseTree, max_mutants: int = -1) -> list[ParseTree]:
    """
    Computes a list of mutations of the given TA such that for each mutation one sync constraint is removed from a synchronisation with more than one sync constraint.

    :param tree: AST of TA to be mutated
    :param max_mutants: maximum number of mutations, not supported for network operators yet: any value other than -1 creates no mutations
    :return: list of mutated ASTs
    """

    # a maximum number of mutations is not supported for network operators yet
    if(max_mutants != -1):
        print("remove_sync_constraint: a maximum number of mutations is not supported for network operators yet, so no mutations are created.")
        return []

    mutations = []

    for sync in tree.find_data("sync_declaration"):

        # only remove sync constraints from synchronisation if there are more than two
        if(len(sync.children[2].children) > 3):
            
            # skip colons
            for i in range(0, len(sync.children[2].children), 2):
                altered_sync = copy.deepcopy(sync)
                
                # remove sync constraint
                altered_sync.children[2].children.pop(i)

                # remove preceding and succeeding colons if necessary
                if(i == len(sync.children[2].children) - 1):
                    altered_sync.children[2].children.pop(i - 1)
                else: 
                    altered_sync.children[2].children.pop(i)

                # exchange node
                mutations.append(AST_tools.exchange_node(tree, sync, altered_sync))

    return mutations